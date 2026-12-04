from dataclasses import asdict
from uuid import uuid4
from collections import OrderedDict
from threading import Lock
from time import monotonic
from sqlite3 import Error as SQLiteError

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from core.material_api import router as material_router
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError, BaseModel, Field, ConfigDict, StrictStr
from core.material_store import list_material_candidates, DB_PATH as MATERIAL_DB_PATH
from core.material_retrieval import retrieve_material_snippets
from core.material_analysis import analyze_materials
from core.material_supplement import run_supplement
from core.material_draft import draft_sources, generate_material_draft, required_places
from tools.material_search import search_material_candidates
from tools.amap_place_tool import search_amap_places
from core.trip_input import parse_trip_request

from agents.conversation_agent import ConversationAgent
from agents.edit_draft_agent import EditDraftAgent
from agents.travel_tools import create_web_travel_agent
from core.chat_contract import ChatRequest, EditDraft
from core.chat_service import needs_travel_tools, reply_to_chat, reply_with_travel_tools
from core.edit_draft_service import confirm_edit_draft, generate_edit_draft
from core.edit_target import resolve_edit_target
from core.config import LLMConfig
from core.exceptions import LLMError
from core.trip_edit import edit_day
from core.trip_place_completion import complete_endpoint_citycodes
from core.trip_routes import enrich_trip_routes, refresh_edited_day_routes, complete_missing_routes
from core.llm_client import OpenAICompatibleClient
from core.trip_models import Itinerary
from core.trip_service import plan_trip
from core.trip_parser import parse_trip_text
from core.trip_store import (
    itinerary_fingerprint, update_itinerary_if_unchanged,
    delete_itinerary, list_saved_plans, load_itinerary, load_preferences, save_itinerary,
    save_preferences, update_itinerary,
)
from core.map_view import build_map_days
from core.model_usage import request_id, purpose, conversation_id, conversation_usage

load_dotenv()

app = FastAPI(title="Travel Agent Lab", version="0.4.0")
app.include_router(material_router)


@app.middleware("http")
async def model_request_context(request, call_next):
    identifier = uuid4().hex
    request_token = request_id.set(identifier)
    chat_identifier = request.headers.get("X-Conversation-ID") if hasattr(request, "headers") else None
    if chat_identifier is not None:
        try:
            from uuid import UUID
            chat_identifier = str(UUID(chat_identifier))
        except ValueError:
            from fastapi.responses import JSONResponse
            request_id.reset(request_token)
            return JSONResponse(status_code=422, content={"detail": "对话ID必须为UUID"})
    conversation_token = conversation_id.set(chat_identifier)
    path = request.url.path
    label = {"/api/plans": "planning", "/api/plans/parse": "requirement_parse",
             "/api/chat": "conversation",
             "/api/materials/retrieve": "material_relevance",
             "/api/materials/analyze": "material_analysis",
             "/api/materials/draft": "material_draft"}.get(path, "other")
    if path.endswith("/edit-draft"):
        label = "edit_description"
    purpose_token = purpose.set(label)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = identifier
        return response
    finally:
        purpose.reset(purpose_token)
        conversation_id.reset(conversation_token)
        request_id.reset(request_token)


@app.get("/api/usage/conversations/{identifier}")
def get_conversation_usage(identifier: str):
    from uuid import UUID
    try:
        identifier = str(UUID(identifier))
    except ValueError:
        raise HTTPException(status_code=422, detail="对话ID必须为UUID") from None
    return conversation_usage(identifier)

@app.get("/")
def service_info() -> dict[str, str]:
    """提供本地后端入口说明，不调用模型或外部服务。"""
    return {
        "service": "Travel Agent Lab API",
        "message": "后端服务已启动，请在前端页面使用旅行规划功能。",
        "docs": "/docs",
        "frontend": "http://127.0.0.1:5173",
    }

generated_plans: dict[str, Itinerary] = {}

def create_llm() -> OpenAICompatibleClient:
    config = LLMConfig.from_env()
    return OpenAICompatibleClient(
        model=config.model,
        api_key=config.api_key,
        base_url=config.base_url,
        timeout=config.timeout,
        temperature=config.temperature,
        provider=config.provider,
    )

class MaterialRetrievalRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    trip: dict[str, StrictStr]
    plan_id: StrictStr | None = None
    selected_material_ids: list[StrictStr] = Field(default_factory=list, max_length=100)
    max_calls: int = Field(strict=True, ge=0, le=10)
    max_input_chars: int = Field(strict=True, ge=1, le=20000)
    max_output_chars: int = Field(strict=True, ge=1, le=4000)


class MaterialAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    trip: dict[str, StrictStr]
    plan_id: StrictStr | None = None
    selected_material_ids: list[StrictStr] = Field(default_factory=list, max_length=100)
    max_relevance_calls: int = Field(strict=True, ge=0, le=10)
    max_pair_calls: int = Field(strict=True, ge=0, le=10)
    max_relevance_input_chars: int = Field(strict=True, ge=1, le=20000)
    max_relevance_output_chars: int = Field(strict=True, ge=1, le=4000)
    max_pair_input_chars: int = Field(strict=True, ge=1, le=20000)
    max_pair_output_chars: int = Field(strict=True, ge=1, le=4000)
    max_coverage_calls: int = Field(default=0, strict=True, ge=0, le=1)
    max_coverage_input_chars: int = Field(default=20000, strict=True, ge=1, le=20000)
    max_coverage_output_chars: int = Field(default=4000, strict=True, ge=1, le=4000)


_material_analyses = OrderedDict()
_material_analyses_lock = Lock()


class MaterialPlaceRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    analysis_id: StrictStr
    keyword: StrictStr = Field(min_length=1, max_length=64)


class MaterialDraftRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    analysis_id: StrictStr


@app.post('/api/materials/draft')
def create_material_draft(body: MaterialDraftRequest):
    with _material_analyses_lock:
        saved = _material_analyses.get(body.analysis_id)
        if saved is None or monotonic() - saved['created'] > 900:
            raise HTTPException(409, '分析已失效，请重新分析')
        if saved.get('draft_running'):
            raise HTTPException(409, '草案正在生成')
        choices = {name: place for name, place in saved['place_choices'].items() if place is not None}
        trip = saved['trip']
        if trip.days > 30:
            raise HTTPException(422, '资料草案最多支持30天')
        required = required_places(trip.preferences)
        if missing := [name for name in required if name not in choices]:
            raise HTTPException(422, '请先核对并确认必去地点：' + '、'.join(missing))
        if not choices:
            raise HTTPException(422, '请先核对并确认至少一个规划地点')
        sources = draft_sources(saved['snippets'], saved['result'])
        if not sources:
            raise HTTPException(422, '请先补充可引用的资料或搜索候选')
        places = list({place.place_id: place for place in choices.values()}.values())
        required_ids = {choices[name].place_id for name in required}
        gaps = saved['gaps']
        saved['draft_running'] = True
    try:
        itinerary, citations = generate_material_draft(
            _LazyMaterialModel(), trip, places, required_ids, sources, gaps,
        )
        plan_id = uuid4().hex
        generated_plans[plan_id] = itinerary
        return dict(plan_id=plan_id, itinerary=asdict(itinerary), citations=citations,
                    sources=itinerary.material_snapshot['sources'], unresolved_gaps=gaps)
    except (ValueError, RuntimeError, LLMError, TypeError, AttributeError, KeyError, OverflowError):
        raise HTTPException(502, '草案生成失败或未通过校验，请检查依据后重试') from None
    finally:
        with _material_analyses_lock:
            saved['draft_running'] = False


@app.post('/api/materials/places')
def lookup_material_place(body: MaterialPlaceRequest):
    keyword = body.keyword.strip()
    with _material_analyses_lock:
        saved = _material_analyses.get(body.analysis_id)
        if saved is None or monotonic() - saved['created'] > 900:
            raise HTTPException(409, '分析已失效，请重新分析')
        if not keyword or not any(keyword in text for text in saved['place_sources']):
            raise HTTPException(422, '请输入采用片段或旅行偏好中的地名原文')
        lookups = saved['place_lookups']
        if keyword in lookups:
            if lookups[keyword] is None:
                raise HTTPException(409, '该地名正在查询')
            return lookups[keyword]
        if len(lookups) >= 3:
            raise HTTPException(409, '本次分析已查询三个地名')
        lookups[keyword] = None
    result = dict(status='failed', candidates=[])
    try:
        places = search_amap_places(saved['trip'].destination, keyword)
        unique = {}
        for place in places:
            unique.setdefault(place.place_id, place)
        result = dict(status='candidates' if unique else 'no_match', candidates=list(unique.values()))
    except (RuntimeError, ValueError):
        pass
    finally:
        with _material_analyses_lock:
            lookups[keyword] = result
    return result


class MaterialPlaceChoice(MaterialPlaceRequest):
    place_id: StrictStr | None


@app.put('/api/materials/places/choice')
def choose_material_place(body: MaterialPlaceChoice):
    keyword = body.keyword.strip()
    with _material_analyses_lock:
        saved = _material_analyses.get(body.analysis_id)
        if saved is None or monotonic() - saved['created'] > 900:
            raise HTTPException(409, '分析已失效，请重新分析')
        lookup = saved['place_lookups'].get(keyword)
        if lookup is None:
            raise HTTPException(409, '请先完成该地名查询')
        choice = next((p for p in lookup['candidates'] if p.place_id == body.place_id), None)
        if body.place_id is not None and choice is None:
            raise HTTPException(422, '请选择本次查询返回的候选地点')
        saved['place_choices'][keyword] = choice
        return dict(place=choice)


class MaterialSupplementRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    analysis_id: StrictStr
    max_searches: int = Field(strict=True, ge=0, le=3)


@app.post('/api/materials/supplement')
def supplement_saved_materials(body: MaterialSupplementRequest):
    with _material_analyses_lock:
        saved = _material_analyses.get(body.analysis_id)
        if saved is None or monotonic() - saved['created'] > 900:
            raise HTTPException(status_code=409, detail='分析结果已失效，请重新分析资料')
        if saved['running']:
            raise HTTPException(status_code=409, detail='该分析正在补搜，请等待完成')
        if saved['result'] is not None:
            return saved['result']
        saved['running'] = True
    try:
        result = run_supplement(saved['trip'], saved['gaps'], search_material_candidates,
                                max_searches=body.max_searches)
        with _material_analyses_lock:
            saved['result'] = result
        return result
    finally:
        with _material_analyses_lock:
            saved['running'] = False


def _material_scope(body):
    try:
        request = parse_trip_request(body.trip)
        if body.plan_id is not None:
            if not body.plan_id.strip():
                raise ValueError('旅程ID不能为空')
            if not any(plan['plan_id'] == body.plan_id for plan in list_saved_plans()):
                raise HTTPException(status_code=404, detail='已保存旅程不存在')
        candidates = list_material_candidates(
            body.plan_id, body.selected_material_ids, db_path=MATERIAL_DB_PATH)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='选择的资料不存在，请刷新后重试') from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return request, candidates


class _LazyMaterialModel:
    def __init__(self):
        self.client = None

    def generate(self, messages, system_prompt):
        if self.client is None:
            self.client = create_llm()
        return self.client.generate(messages, system_prompt=system_prompt)


@app.post('/api/materials/retrieve')
def retrieve_saved_materials(body: MaterialRetrievalRequest):
    request, candidates = _material_scope(body)
    try:
        result = retrieve_material_snippets(
            request, candidates, _LazyMaterialModel(), max_calls=body.max_calls,
            max_input_chars=body.max_input_chars, max_output_chars=body.max_output_chars)
    except (ValueError, LLMError) as exc:
        raise HTTPException(status_code=502, detail='资料检索服务不可用，请核对配置或用量后重试') from exc
    return asdict(result)


@app.post('/api/materials/analyze')
def analyze_saved_materials(body: MaterialAnalysisRequest):
    request, candidates = _material_scope(body)
    if len(candidates) > 100:
        raise HTTPException(status_code=422, detail='单次最多分析100份候选资料，请缩小范围')
    try:
        result = analyze_materials(request, candidates, _LazyMaterialModel(),
            max_relevance_calls=body.max_relevance_calls, max_pair_calls=body.max_pair_calls,
            max_relevance_input_chars=body.max_relevance_input_chars,
            max_relevance_output_chars=body.max_relevance_output_chars,
            max_pair_input_chars=body.max_pair_input_chars,
            max_pair_output_chars=body.max_pair_output_chars,
            max_coverage_calls=body.max_coverage_calls,
            max_coverage_input_chars=body.max_coverage_input_chars,
            max_coverage_output_chars=body.max_coverage_output_chars)
    except (ValueError, LLMError) as exc:
        raise HTTPException(status_code=502, detail='资料分析服务不可用，请核对配置或用量后重试') from exc
    identifier = uuid4().hex
    with _material_analyses_lock:
        now = monotonic()
        for key in list(_material_analyses):
            if now - _material_analyses[key]['created'] > 900:
                del _material_analyses[key]
        while len(_material_analyses) >= 100:
            _material_analyses.popitem(last=False)
        _material_analyses[identifier] = dict(created=now, trip=request,
            place_sources=[s.text for s in result.retrieval.snippets] + list(request.preferences),
            snippets=result.retrieval.snippets, place_lookups={}, place_choices={},
            gaps=asdict(result)['gaps'], running=False, result=None)
    return dict(asdict(result), analysis_id=identifier)


@app.post("/api/plans")
def create_plan(raw_request: dict[str, str]) -> dict:
    try:
        effective_request = dict(raw_request)
        if not effective_request.get("preferences", "").strip():
            effective_request["preferences"] = ",".join(load_preferences())
        itinerary = plan_trip(create_llm(), effective_request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    plan_id = uuid4().hex
    generated_plans[plan_id] = itinerary
    return {
        "plan_id": plan_id,
        "itinerary": jsonable_encoder(asdict(itinerary)),
        "map_days": build_map_days(itinerary),
    }

@app.post("/api/plans/parse")
def parse_request(raw_request: dict[str, str]) -> dict:
    """把一句自然语言需求解析为表单字段；只解析，不保存，不生成行程。"""
    text = raw_request.get("text", "")
    try:
        return parse_trip_text(create_llm(), text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/chat")
def chat(raw_request: dict) -> dict:
    """回答普通问题；编辑草案和保存留待后续步骤。"""
    try:
        request = ChatRequest.model_validate(raw_request)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_context=False)) from exc

    itinerary = None
    if request.plan_id is not None:
        itinerary = load_itinerary(request.plan_id) or generated_plans.get(request.plan_id)
        if itinerary is None:
            raise HTTPException(status_code=404, detail="行程不存在")

    if itinerary is not None:
        resolved = resolve_edit_target(request.text, itinerary)
        if resolved is not None:
            return resolved.model_dump(mode="json")

    try:
        llm = create_llm()
        if needs_travel_tools(request.text):
            token = purpose.set("travel_tool_reasoning")
            try:
                response = reply_with_travel_tools(create_web_travel_agent(llm), request, itinerary)
            finally:
                purpose.reset(token)
        else:
            response = reply_to_chat(ConversationAgent(llm), request, itinerary)
    except (LLMError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return response.model_dump(mode="json")


@app.post("/api/plans/{plan_id}/edit-draft")
def create_edit_draft(plan_id: str, raw: dict) -> dict:
    """生成替换预览；不保存行程。"""
    itinerary = load_itinerary(plan_id) or generated_plans.get(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="行程不存在")
    try:
        day_number = raw["day_number"]
        activity_index = raw["activity_index"]
        original_place_id = raw["original_place_id"]
        candidate_place_id = raw["candidate_place_id"]
        if type(day_number) is not int or type(activity_index) is not int:
            raise ValueError("目标序号必须是整数")
        if not all(isinstance(item, str) and item.strip() for item in (original_place_id, candidate_place_id)):
            raise ValueError("地点 ID 不能为空")
        response = generate_edit_draft(
            lambda: EditDraftAgent(create_llm()), itinerary, plan_id, day_number,
            activity_index, original_place_id, candidate_place_id,
        )
    except (KeyError, ValueError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (LLMError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return response.model_dump(mode="json")


@app.post("/api/plans/{plan_id}/edit-draft/confirm")
def confirm_plan_edit_draft(plan_id: str, raw: dict) -> dict:
    """确认草案并原子更新已保存行程。"""
    itinerary = load_itinerary(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="已保存行程不存在")
    try:
        draft = EditDraft.model_validate(raw)
        return confirm_edit_draft(itinerary, plan_id, draft)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/preferences")
def get_preferences() -> dict:
    return {"preferences": load_preferences()}


@app.put("/api/preferences")
def put_preferences(raw: dict) -> dict:
    preferences = raw.get("preferences")
    if not isinstance(preferences, list) or any(
        not isinstance(item, str) for item in preferences
    ):
        raise HTTPException(status_code=422, detail="preferences 必须是字符串列表")
    try:
        return {"preferences": save_preferences(preferences)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get("/api/plans")
def get_saved_plans() -> dict:
    return {"plans": list_saved_plans()}

@app.post("/api/plans/{plan_id}/save")
def save_plan(plan_id: str) -> dict:
    itinerary = generated_plans.get(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="行程不存在")

    try:
        save_itinerary(plan_id, itinerary)
    except (OSError, SQLiteError):
        raise HTTPException(503, '暂时无法保存行程，请重试') from None
    return {"plan_id": plan_id, "saved": True}


@app.get("/api/plans/{plan_id}")
def get_plan(plan_id: str) -> dict:
    itinerary = load_itinerary(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="行程不存在或尚未保存")

    return {
        "plan_id": plan_id,
        "itinerary": jsonable_encoder(asdict(itinerary)),
        "map_days": build_map_days(itinerary),
    }


@app.delete("/api/plans/{plan_id}")
def delete_plan(plan_id: str) -> dict:
    deleted_saved = delete_itinerary(plan_id)
    deleted_generated = generated_plans.pop(plan_id, None) is not None
    if not deleted_saved and not deleted_generated:
        raise HTTPException(status_code=404, detail="行程不存在")
    return {"plan_id": plan_id, "deleted": True}


@app.put("/api/plans/{plan_id}/days/{day_number}")
def update_plan_day(plan_id: str, day_number: int, raw: dict) -> dict:
    itinerary = load_itinerary(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="已保存行程不存在")

    try:
        edited = edit_day(itinerary, day_number, raw)
        edited = refresh_edited_day_routes(itinerary, edited, day_number)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not update_itinerary(plan_id, edited):
        raise HTTPException(status_code=404, detail="已保存行程不存在")

    return {
        "plan_id": plan_id,
        "itinerary": jsonable_encoder(asdict(edited)),
        "map_days": build_map_days(edited),
    }


@app.post("/api/plans/{plan_id}/routes/complete")
def complete_plan_routes(plan_id: str) -> dict:
    itinerary = load_itinerary(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="已保存行程不存在")
    fingerprint = itinerary_fingerprint(itinerary)
    updated = complete_missing_routes(itinerary)
    if not update_itinerary_if_unchanged(plan_id, updated, fingerprint):
        raise HTTPException(status_code=409, detail="行程已变化，请重新打开后补全交通")
    return {"plan_id": plan_id, "itinerary": jsonable_encoder(asdict(updated)),
            "map_days": build_map_days(updated)}


@app.post("/api/plans/{plan_id}/routes/replan")
def replan_plan_routes(plan_id: str) -> dict:
    """显式重新查询已保存行程的全部交通段，不调用模型或补查地点。"""
    itinerary = load_itinerary(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="已保存行程不存在")
    fingerprint = itinerary_fingerprint(itinerary)
    updated = enrich_trip_routes(itinerary)
    if not update_itinerary_if_unchanged(plan_id, updated, fingerprint):
        raise HTTPException(status_code=409, detail="行程已变化，请重新打开后重新规划交通")
    return {"plan_id": plan_id, "itinerary": jsonable_encoder(asdict(updated)),
            "map_days": build_map_days(updated)}


@app.post("/api/plans/{plan_id}/places/citycodes/complete")
def complete_plan_citycodes(plan_id: str) -> dict:
    """只补齐已保存行程交通端点的缺失编码，不重新查询路线。"""
    itinerary = load_itinerary(plan_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail="已保存行程不存在")
    fingerprint = itinerary_fingerprint(itinerary)
    try:
        updated, completed, missing = complete_endpoint_citycodes(itinerary)
    except (ValueError, RuntimeError):
        raise HTTPException(status_code=502, detail="地点城市编码补齐失败，未保存本次结果") from None
    if not update_itinerary_if_unchanged(plan_id, updated, fingerprint):
        raise HTTPException(status_code=409, detail="行程已变化，请重新打开后补齐城市编码")
    return {"plan_id": plan_id, "itinerary": jsonable_encoder(asdict(updated)),
            "map_days": build_map_days(updated),
            "completed_count": completed, "missing_count": missing}

from core.llm_client import OpenAICompatibleClient
from core.trip_models import Itinerary
from core.trip_planner import generate_itinerary
from core.trip_sources import gather_trip_sources
from core.trip_input import parse_trip_request
from core.trip_routes import enrich_trip_routes, _preferred_mode
from core.trip_place_completion import complete_endpoint_citycodes


def plan_trip(
    llm: OpenAICompatibleClient,
    raw_request: dict[str, str],
) -> Itinerary:
    """把外部输入转换为请求，并复用 v0.3.0 的完整规划与校验流程。"""
    request = parse_trip_request(raw_request)
    places, weather, evidence = gather_trip_sources(request)
    itinerary = generate_itinerary(
        llm,
        request,
        places,
        weather,
        evidence,
    )
    # 公交策略依赖真实城市编码；只补实际交通端点，已有码不重复查询。
    # 明确步行/驾车无需城市编码。详情故障中止生成，不悄悄跳过公交。
    if _preferred_mode(request.preferences) not in ("walking", "driving"):
        try:
            itinerary, _, _ = complete_endpoint_citycodes(itinerary)
        except (ValueError, RuntimeError) as exc:
            raise RuntimeError("交通端点城市编码补齐失败，行程生成未完成") from exc
    return enrich_trip_routes(itinerary)

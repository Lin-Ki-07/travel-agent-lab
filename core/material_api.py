from fastapi import APIRouter, HTTPException
from core.material_store import list_materials, save_material, list_folders, create_folder, material_plan_ids, set_material_plan
from core.material_store import list_plan_materials, DuplicateMaterialError
from core.trip_store import list_saved_plans
from core.material_reader import read_material

router = APIRouter(prefix='/api/materials', tags=['materials'])


@router.get('/{material_id}/plans')
def get_material_plans(material_id: str):
    try:
        ids = set(material_plan_ids(material_id))
        return {'plans': [plan for plan in list_saved_plans() if plan['plan_id'] in ids]}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='资料不存在') from exc


@router.put('/{material_id}/plans/{plan_id}')
def link_material_plan(material_id: str, plan_id: str, body: dict):
    linked = body.get('linked')
    if type(linked) is not bool:
        raise HTTPException(status_code=422, detail='linked 必须是布尔值')
    if linked and not any(plan['plan_id'] == plan_id for plan in list_saved_plans()):
        raise HTTPException(status_code=404, detail='请先保存旅程，再关联资料')
    try:
        set_material_plan(material_id, plan_id, linked)
        return get_material_plans(material_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='资料不存在') from exc


@router.post('/{material_id}/read')
def read_saved_material(material_id: str):
    try:
        return read_material(material_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='资料不存在') from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get('')
def get_materials():
    return {'materials': list_materials()}


@router.post('', status_code=201)
def create_material(body: dict):
    try:
        return save_material(body)
    except DuplicateMaterialError as exc:
        raise HTTPException(status_code=409, detail={'code': 'duplicate_url', 'material': exc.material}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put('/{material_id}')
def edit_material(material_id: str, body: dict):
    try:
        return save_material(body, material_id)
    except DuplicateMaterialError as exc:
        raise HTTPException(status_code=409, detail={'code': 'duplicate_url', 'material': exc.material}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='资料不存在') from exc


@router.get('/folders')
def get_folders():
    return {'folders': list_folders()}


@router.post('/folders', status_code=201)
def post_folder(body: dict):
    try:
        return create_folder(body.get('name'))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get('/plans/{plan_id}')
def get_plan_materials(plan_id: str):
    if not any(plan['plan_id'] == plan_id for plan in list_saved_plans()):
        raise HTTPException(status_code=404, detail='已保存旅程不存在')
    return {'materials': list_plan_materials(plan_id)}

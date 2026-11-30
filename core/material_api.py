from fastapi import APIRouter, HTTPException
from core.material_store import list_materials, save_material, list_folders, create_folder
from core.material_reader import read_material

router = APIRouter(prefix='/api/materials', tags=['materials'])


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
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put('/{material_id}')
def edit_material(material_id: str, body: dict):
    try:
        return save_material(body, material_id)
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

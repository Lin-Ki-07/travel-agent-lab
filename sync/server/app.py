"""Isolated synthetic API; no business application imports or network startup."""
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from server.pairing import Pairing, PairingRejected
from server.store import Store, Conflict, InvalidUpdate


class PairRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    protocol_version: Literal[1]
    secret: str = Field(min_length=1, max_length=128)


class UpdateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    protocol_version: Literal[1]
    base_revision: str = Field(min_length=64, max_length=64)
    request_id: str = Field(min_length=16, max_length=80)
    fields: dict


def create_app(pairing: Pairing, store: Store | None = None, snapshot: dict | None = None, *, collection=None, read_only=False):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware('http')
    async def secure_boundary(request, call_next):
        if request.url.scheme != 'https':
            return Response(status_code=400)
        if read_only and (request.url.path not in ('/pair', '/sync/collection') or
                          (request.url.path == '/sync/collection' and request.method != 'GET')):
            return Response(status_code=404, headers={'Cache-Control': 'no-store'})
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post('/pair')
    def pair(body: PairRequest):
        try:
            token = pairing.pair(body.secret)
        except PairingRejected:
            raise HTTPException(401, 'Pairing unavailable') from None
        return {'protocol_version': 1, 'device_token': token}

    @app.get('/sample')
    def sample(authorization: str | None = Header(default=None)):
        token = authorization[7:] if authorization and authorization.startswith('Bearer ') else None
        if not pairing.authorized(token):
            raise HTTPException(401, 'Unauthorized')
        return {'protocol_version': 1, 'sample': {'title': '合成旅行样例', 'description': '仅验证安全下载，不含真实资料。'}}

    def require_device(authorization):
        token = authorization[7:] if authorization and authorization.startswith('Bearer ') else None
        if not pairing.authorized(token):
            raise HTTPException(401, 'Unauthorized')
        if store is None:
            raise HTTPException(503, 'Synthetic store unavailable')

    @app.get('/sync/sample')
    def read_plan(authorization: str | None = Header(default=None)):
        require_device(authorization)
        try:
            return store.read()
        except KeyError:
            raise HTTPException(404, 'Plan missing') from None

    @app.put('/sync/sample')
    def update_plan(body: UpdateRequest, authorization: str | None = Header(default=None)):
        require_device(authorization)
        try:
            return store.update(body.base_revision, body.request_id, body.fields)
        except Conflict:
            raise HTTPException(409, 'Conflict; retain local copy') from None
        except InvalidUpdate:
            raise HTTPException(422, 'Invalid synthetic update') from None
        except KeyError:
            raise HTTPException(404, 'Plan missing') from None

    @app.get('/sync/selected')
    def selected(authorization: str | None = Header(default=None)):
        token = authorization[7:] if authorization and authorization.startswith('Bearer ') else None
        if not pairing.authorized(token):
            raise HTTPException(401, 'Unauthorized')
        if snapshot is None:
            raise HTTPException(404, 'No selected itinerary')
        return snapshot

    @app.get('/sync/collection')
    def selected_collection(authorization: str | None = Header(default=None)):
        token = authorization[7:] if authorization and authorization.startswith('Bearer ') else None
        if not pairing.authorized(token):
            raise HTTPException(401, 'Unauthorized')
        if collection is None:
            raise HTTPException(404, 'No selection available')
        return collection.read()

    return app

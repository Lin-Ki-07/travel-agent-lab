"""Loopback control API, proxied only by the local Web development server."""
import secrets
import sqlite3
import threading
from fastapi import FastAPI, Request, Response, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from server.pair_portal import make_payload, make_svg
from server.selection import read_selection


class SelectionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    plan_ids: list[str] = Field(min_length=1, max_length=20)


def create_control(pairing, selection, database, cert, endpoint, port, web_origin, connect_usb):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    csrf = secrets.token_urlsafe(32)
    lock = threading.Lock()

    @app.middleware('http')
    async def boundary(request: Request, call_next):
        if (request.headers.get('host') != f'127.0.0.1:{port}'
                or request.headers.get('sec-fetch-site') == 'cross-site'):
            response = Response(status_code=403)
        elif request.method != 'GET' and (request.headers.get('origin') != web_origin
                or not secrets.compare_digest(request.headers.get('x-pair-csrf', ''), csrf)):
            response = Response(status_code=403)
        elif request.method != 'GET' and len(await request.body()) > 8192:
            response = Response(status_code=413)
        else:
            response = await call_next(request)
        response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer'})
        return response

    @app.get('/session')
    def session():
        return {'csrf': csrf}

    def select(body):
        if any(not value or len(value) > 128 for value in body.plan_ids):
            raise HTTPException(422, '所选行程编号无效')
        try:
            value = read_selection(database, body.plan_ids)
            connect_usb()
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        except sqlite3.Error:
            raise HTTPException(409, '无法读取已保存行程，请先保存并刷新列表') from None
        except Exception:
            raise HTTPException(503, '请用USB连接一台手机并允许USB调试，然后重试') from None
        return value

    @app.post('/selection')
    def update(body: SelectionRequest):
        with lock:
            value = select(body)
            selection.replace(value)
            return {'count': len(value['plans'])}

    @app.post('/pair')
    def pair(body: SelectionRequest):
        with lock:
            value = select(body)
            payload = make_payload(pairing, cert, endpoint)
            svg = make_svg(payload)
            selection.replace(value)
            return {'svg': svg, 'fingerprint': payload['confirmedSha256'], 'expiresAt': payload['expiresAt']}

    @app.post('/status')
    def status():
        return {'active': pairing.window_active()}

    return app

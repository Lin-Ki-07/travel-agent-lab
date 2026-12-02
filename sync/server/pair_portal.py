"""Loopback-only pairing UI. QR secrets stay in memory; no third-party resources."""
import io
import json
import secrets
import time
from pathlib import Path
import qrcode
import qrcode.image.svg
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse


def make_payload(pairing, cert_path, address):
    pem = cert_path.read_text(encoding='ascii')
    pin = x509.load_pem_x509_certificate(pem.encode('ascii')).fingerprint(hashes.SHA256()).hex()
    return dict(format='travel-lab-pair-v1', computerName='旅行电脑', address=address,
                certificatePem=pem, confirmedSha256=pin, secret=pairing.open_window(),
                expiresAt=int(time.time()*1000)+180000)


def make_svg(payload):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=4)
    # ASCII JSON avoids reader-specific byte-mode character encodings.
    qr.add_data(json.dumps(payload, ensure_ascii=True, separators=(',', ':')))
    qr.make(fit=True)
    stream = io.BytesIO()
    qr.make_image(image_factory=qrcode.image.svg.SvgPathImage).save(stream)
    return stream.getvalue().decode('utf-8')


def create_portal(pairing, cert_path, address, port):
    origin = f'http://127.0.0.1:{port}'
    host = f'127.0.0.1:{port}'
    csrf = secrets.token_urlsafe(32)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware('http')
    async def boundary(request: Request, call_next):
        # Host checking prevents DNS rebinding; origin + custom header prevent cross-site POSTs.
        if request.headers.get('host') != host or request.headers.get('sec-fetch-site') == 'cross-site':
            response = Response(status_code=403)
        elif request.method != 'GET' and (request.headers.get('origin') != origin
                or not secrets.compare_digest(request.headers.get('x-pair-csrf', ''), csrf)):
            response = Response(status_code=403)
        else:
            response = await call_next(request)
        response.headers.update({'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
            'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
            'Content-Security-Policy': "default-src 'none'; script-src 'nonce-"+csrf+"'; style-src 'nonce-"+csrf+"'; connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
        return response

    @app.get('/')
    def page():
        return HTMLResponse(Path(__file__).with_name('pair_portal.html').read_text(encoding='utf-8').replace('__NONCE__', csrf))

    @app.post('/pair')
    def generate():
        payload = make_payload(pairing, cert_path, address)
        return {'svg': make_svg(payload), 'fingerprint': payload['confirmedSha256'], 'expiresAt': payload['expiresAt']}

    @app.post('/status')
    def status():
        return {'active': pairing.window_active()}

    return app

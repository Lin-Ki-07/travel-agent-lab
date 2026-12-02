"""Local Web control + isolated read-only HTTPS phone API. Explicit startup only."""
import argparse
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time
from urllib.parse import urlsplit
import uvicorn
from server.app import create_app
from server.pairing import Pairing
from server.selection import Selection
from server.tls_identity import create_identity
from server.web_control import create_control


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', type=Path, required=True, help='Saved plans database, opened read-only only after Web selection')
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--control-port', type=int, default=8766)
    parser.add_argument('--web-origin', default='http://127.0.0.1:5173')
    args = parser.parse_args()
    origin = urlsplit(args.web_origin)
    if origin.scheme != 'http' or origin.hostname not in ('127.0.0.1', 'localhost') or origin.path or origin.query or origin.fragment or origin.username:
        parser.error('Web origin must be an explicit local HTTP origin')
    runtime = Path(__file__).resolve().parents[1] / 'runtime' / ('web-usb-' + secrets.token_hex(6))
    runtime.mkdir(parents=True)
    cert, key, _ = create_identity(runtime)
    pairing, selection = Pairing(), Selection()
    listeners, servers, threads = [], [], []
    reversed_port = None
    try:
        for port in (0, args.control_port):
            sock = socket.socket()
            listeners.append(sock)
            sock.bind(('127.0.0.1', port))
            sock.listen(16)
        sync_port, control_port = [sock.getsockname()[1] for sock in listeners]

        def connect_usb():
            nonlocal reversed_port
            subprocess.run([args.adb, '-d', 'reverse', f'tcp:{sync_port}', f'tcp:{sync_port}'], check=True, capture_output=True, timeout=10)
            reversed_port = sync_port

        apps = [create_app(pairing, collection=selection, read_only=True),
                create_control(pairing, selection, args.database, cert, f'https://127.0.0.1:{sync_port}', control_port, args.web_origin, connect_usb)]
        for i, app in enumerate(apps):
            tls = dict(ssl_certfile=str(cert), ssl_keyfile=str(key)) if i == 0 else {}
            server = uvicorn.Server(uvicorn.Config(app, proxy_headers=False, access_log=False, log_level='critical', lifespan='off', **tls))
            thread = threading.Thread(target=server.run, kwargs={'sockets': [listeners[i]]}, daemon=True)
            servers.append(server)
            threads.append(thread)
            thread.start()
        deadline = time.monotonic() + 10
        while not all(server.started for server in servers) and time.monotonic() < deadline:
            time.sleep(.02)
        if not all(server.started for server in servers):
            raise RuntimeError('Sync service startup failed')
        print(f'Web sync ready: {args.web_origin}; control port {control_port}. No database read until selection.', flush=True)
        while all(thread.is_alive() for thread in threads):
            time.sleep(.5)
    except KeyboardInterrupt:
        pass
    finally:
        pairing.revoke()
        for server in servers:
            server.should_exit = True
        for thread in threads:
            thread.join(timeout=10)
        for sock in listeners:
            sock.close()
        if reversed_port is not None:
            subprocess.run([args.adb, '-d', 'reverse', '--remove', f'tcp:{reversed_port}'], capture_output=True, timeout=10)


if __name__ == '__main__':
    main()

"""Local-only launcher. Pairing management stays on this process's console."""
from pathlib import Path
import threading
import uvicorn
from server.app import create_app
from server.pairing import Pairing
from server.pair_file import write_pair_file
from server.store import Store


def main():
    runtime = Path(__file__).resolve().parents[1] / 'runtime'
    cert, key = runtime / 'server.pem', runtime / 'server.key'
    if not cert.is_file() or not key.is_file():
        raise SystemExit('Create and review the local TLS identity first')
    pairing = Pairing()
    server = uvicorn.Server(uvicorn.Config(create_app(pairing, Store(str(runtime / "synthetic.db"))), host='127.0.0.1', port=8443,
        ssl_certfile=str(cert), ssl_keyfile=str(key), proxy_headers=False, access_log=False, log_level='warning'))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while thread.is_alive():
            command = input('pair / revoke / stop: ').strip()
            if command == 'pair':
                path = runtime / ('pair-' + __import__('secrets').token_hex(6) + '.json')
                fingerprint = write_pair_file(path, pairing, cert, 'https://127.0.0.1:8443')
                print('Pair file created in private runtime; expires in 180 seconds.')
                print('Compare certificate SHA-256 on your phone:', fingerprint)
            elif command == 'revoke':
                pairing.revoke()
            elif command == 'stop':
                break
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        pairing.revoke()
        server.should_exit = True
        thread.join(timeout=10)


if __name__ == '__main__':
    main()

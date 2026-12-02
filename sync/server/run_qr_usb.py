"""USB QR pairing trial. No pair files, no LAN listener, no business DB access."""
from pathlib import Path
import argparse
import json
import secrets
import socket
import subprocess
import threading
import time
import uvicorn
from server.app import create_app
from server.pair_portal import create_portal
from server.pairing import Pairing
from server.store import Store
from server.tls_identity import create_identity


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--snapshot', type=Path, help='Explicitly selected read-only snapshot JSON; omitted means synthetic only')
    parser.add_argument('--adb', default='adb', help='ADB executable path or command')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    runtime=root/'runtime'/('qr-usb-'+secrets.token_hex(6))
    runtime.mkdir(parents=True)
    cert,key,_=create_identity(runtime)
    pairing=Pairing()
    snapshot=json.loads(args.snapshot.read_text(encoding='utf-8')) if args.snapshot else None
    adb=args.adb
    listeners=[]; servers=[]; threads=[]; reversed_port=None
    try:
        for _ in range(2):
            listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(16);listeners.append(listener)
        sync_port,ui_port=[sock.getsockname()[1] for sock in listeners]
        apps=[create_app(pairing,Store(str(runtime/'synthetic.db')),snapshot),create_portal(pairing,cert,f'https://127.0.0.1:{sync_port}',ui_port)]
        for i,app in enumerate(apps):
            tls=dict(ssl_certfile=str(cert),ssl_keyfile=str(key)) if i==0 else {}
            server=uvicorn.Server(uvicorn.Config(app,proxy_headers=False,access_log=False,log_level='critical',lifespan='off',**tls))
            thread=threading.Thread(target=server.run,kwargs={'sockets':[listeners[i]]},daemon=True)
            servers.append(server);threads.append(thread);thread.start()
        deadline=time.monotonic()+10
        while not all(s.started for s in servers) and time.monotonic()<deadline:time.sleep(.02)
        if not all(s.started for s in servers):raise RuntimeError('Startup failed')
        subprocess.run([adb,'-d','reverse',f'tcp:{sync_port}',f'tcp:{sync_port}'],check=True,capture_output=True)
        reversed_port=sync_port
        print(f'PAIR_PAGE=http://127.0.0.1:{ui_port}/',flush=True)
        print('USB QR service ready; expires after 30 minutes. No secrets written to files.',flush=True)
        deadline=time.monotonic()+1800
        while time.monotonic()<deadline and all(t.is_alive() for t in threads):time.sleep(.5)
    except KeyboardInterrupt:
        pass
    finally:
        pairing.revoke()
        for server in servers:server.should_exit=True
        for thread in threads:thread.join(timeout=10)
        for listener in listeners:listener.close()
        if reversed_port is not None:subprocess.run([adb,'-d','reverse','--remove',f'tcp:{reversed_port}'],capture_output=True)


if __name__=='__main__':main()

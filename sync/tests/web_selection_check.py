"""Synthetic actual-Web/control integration. Does not load business env or DB."""
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
import uvicorn
from server.pairing import Pairing
from server.selection import Selection
from server.tls_identity import create_identity
from server.web_control import create_control


def main():
    root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        database = work / 'synthetic.db'
        db = sqlite3.connect(database)
        db.execute('CREATE TABLE saved_plans(plan_id TEXT,schema_version INTEGER,itinerary_json TEXT)')
        for id in ('a', 'b', 'c'):
            db.execute('INSERT INTO saved_plans VALUES(?,?,?)', (id, 1, json.dumps({'request': {'destination': f'Synthetic {id}'}, 'places': [], 'daily_plans': []})))
        db.commit()
        db.close()
        before = database.read_bytes()
        cert, _, _ = create_identity(work / 'tls')
        selection = Selection()
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        sock.listen(16)
        control_port = sock.getsockname()[1]
        app = create_control(Pairing(), selection, database, cert, 'https://127.0.0.1:12345', control_port, 'http://127.0.0.1:5187', lambda: None)
        server = uvicorn.Server(uvicorn.Config(app, proxy_headers=False, access_log=False, log_level='critical', lifespan='off'))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started and time.monotonic() < deadline:
                time.sleep(.01)
            assert server.started
            subprocess.run(['node', str(root/'sync/tests/web_selection_check.cjs'), str(control_port), str(work)], check=True, timeout=90, env=os.environ.copy())
            assert [p['plan_id'] for p in selection.read()['plans']] == ['b']
            assert before == database.read_bytes()
            print('PASS: actual Web selection/modal/refresh/close and loopback proxy control; exact selected snapshots; DB unchanged')
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            sock.close()


if __name__ == '__main__':
    main()

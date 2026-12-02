"""Real HTTPS round trip, ephemeral loopback only. No secrets in test output."""
import socket
import ssl
import tempfile
import threading
import time
import unittest
import httpx
import uvicorn
from server.app import create_app
from server.pairing import Pairing
from server.tls_identity import create_identity


class HttpsFlowTests(unittest.TestCase):
    def test_pair_download_revoke_over_verified_tls(self):
        with tempfile.TemporaryDirectory() as directory:
            cert, key, _ = create_identity(directory)
            pairing = Pairing()
            listener = socket.socket()
            listener.bind(('127.0.0.1', 0))
            listener.listen(16)
            port = listener.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(create_app(pairing),
                ssl_certfile=str(cert), ssl_keyfile=str(key), proxy_headers=False,
                access_log=False, log_level='critical', lifespan='off'))
            thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 5
                while not server.started and thread.is_alive() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(server.started, 'HTTPS server did not start')
                context = ssl.create_default_context(cafile=str(cert))
                with httpx.Client(base_url=f'https://127.0.0.1:{port}', verify=context,
                                  trust_env=False, follow_redirects=False, timeout=5) as client:
                    self.assertEqual(client.get('/sample').status_code, 401)
                    self.assertEqual(client.post('/pair', json={'protocol_version': 1, 'secret': 'wrong'}).status_code, 401)
                    secret = pairing.open_window()
                    result = client.post('/pair', json={'protocol_version': 1, 'secret': secret})
                    self.assertEqual(result.status_code, 200)
                    headers = {'Authorization': 'Bearer ' + result.json()['device_token']}
                    sample = client.get('/sample', headers=headers)
                    self.assertEqual(sample.status_code, 200)
                    self.assertEqual(sample.json()['sample']['title'], '合成旅行样例')
                    self.assertEqual(sample.headers['cache-control'], 'no-store')
                    self.assertEqual(client.post('/pair', json={'protocol_version': 1, 'secret': secret}).status_code, 401)
                    pairing.revoke()
                    self.assertEqual(client.get('/sample', headers=headers).status_code, 401)
                with tempfile.TemporaryDirectory() as other:
                    other_cert, _, _ = create_identity(other)
                    with httpx.Client(verify=ssl.create_default_context(cafile=str(other_cert)), trust_env=False, timeout=5) as client:
                        with self.assertRaises(httpx.ConnectError):
                            client.get(f'https://127.0.0.1:{port}/sample')
            finally:
                pairing.revoke()
                server.should_exit = True
                thread.join(timeout=10)
                listener.close()
                self.assertFalse(thread.is_alive(), 'Temporary server did not stop')


if __name__ == '__main__':
    unittest.main()

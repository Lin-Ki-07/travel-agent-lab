import socket
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from server.app import create_app
from server.pairing import Pairing


class ApiTests(unittest.TestCase):
    def setUp(self):
        original_connect = socket.socket.connect
        def guarded_connect(sock, address):
            # Windows asyncio uses TCP loopback to implement its internal socketpair.
            if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
                return original_connect(sock, address)
            raise AssertionError('External network forbidden')
        self.network = patch.object(socket.socket, 'connect', new=guarded_connect)
        self.network.start()
        self.addCleanup(self.network.stop)
        self.pairing = Pairing()
        self.client = TestClient(create_app(self.pairing), base_url='https://testserver')

    def test_unauthorized_and_revoke(self):
        self.assertEqual(self.client.get('/sample').status_code, 401)
        secret = self.pairing.open_window()
        result = self.client.post('/pair', json={'protocol_version': 1, 'secret': secret})
        self.assertEqual(result.status_code, 200)
        token = result.json()['device_token']
        headers = {'Authorization': 'Bearer ' + token}
        response = self.client.get('/sample', headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(response.json()['sample']['title'], '合成旅行样例')
        self.pairing.revoke()
        self.assertEqual(self.client.get('/sample', headers=headers).status_code, 401)

    def test_protocol_extra_fields_and_wrong_secret(self):
        secret = self.pairing.open_window()
        for body in ({'protocol_version': 2, 'secret': secret}, {'protocol_version': 1, 'secret': secret, 'extra': True}):
            self.assertEqual(self.client.post('/pair', json=body).status_code, 422)
        self.assertEqual(self.client.post('/pair', json={'protocol_version': 1, 'secret': 'wrong'}).status_code, 401)

    def test_http_and_business_routes_rejected(self):
        with TestClient(create_app(self.pairing), base_url='http://testserver') as client:
            self.assertEqual(client.get('/sample').status_code, 400)
        for path in ('/api/plans', '/docs', '/openapi.json', '/revoke'):
            self.assertEqual(self.client.get(path).status_code, 404)


if __name__ == '__main__':
    unittest.main()

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from server.app import create_app
from server.pairing import Pairing
from server.selection import Selection, read_selection
from server.tls_identity import create_identity
from server.web_control import create_control


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = self.root / 'synthetic.db'
        with sqlite3.connect(self.db) as db:
            db.execute('CREATE TABLE saved_plans(plan_id TEXT PRIMARY KEY,schema_version INTEGER,itinerary_json TEXT)')
            for id in ('a', 'b', 'c'):
                data = {'request': {'destination': f'Synthetic {id}'}, 'places': [], 'daily_plans': []}
                db.execute('INSERT INTO saved_plans VALUES(?,?,?)', (id, 1, json.dumps(data)))
        db.close()
        self.before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.selection, self.pairing = Selection(), Pairing()
        cert, _, _ = create_identity(self.root / 'tls')
        self.usb_calls = 0
        self.usb_fail = False

        def usb():
            self.usb_calls += 1
            if self.usb_fail:
                raise RuntimeError('synthetic unavailable')

        self.client = TestClient(create_control(self.pairing, self.selection, self.db, cert,
            'https://127.0.0.1:12345', 8766, 'http://127.0.0.1:5173', usb), base_url='http://127.0.0.1:8766')
        self.headers = {'Origin': 'http://127.0.0.1:5173', 'X-Pair-CSRF': self.client.get('/session').json()['csrf']}

    def tearDown(self):
        self.assertEqual(self.before, hashlib.sha256(self.db.read_bytes()).hexdigest())
        self.client.close()
        self.temp.cleanup()

    def test_exact_selection_readonly_and_repeated_update(self):
        result = self.client.post('/pair', headers=self.headers, json={'plan_ids': ['b', 'a']})
        self.assertEqual(result.status_code, 200)
        self.assertIn('<svg', result.json()['svg'])
        self.assertEqual([p['plan_id'] for p in self.selection.read()['plans']], ['b', 'a'])
        self.assertEqual(self.usb_calls, 1)
        original = self.selection.read()['plans'][0]['revision']
        result = self.client.post('/selection', headers=self.headers, json={'plan_ids': ['b']})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.selection.read()['plans'][0]['revision'], original)

    def test_failed_choice_or_usb_retains_previous_selection(self):
        self.selection.replace(read_selection(self.db, ['a']))
        for ids in [[], ['b', 'missing'], ['a', 'a'], ['a'] * 21]:
            self.assertEqual(self.client.post('/selection', headers=self.headers, json={'plan_ids': ids}).status_code, 422)
            self.assertEqual(self.selection.read()['plans'][0]['plan_id'], 'a')
        self.usb_fail = True
        self.assertEqual(self.client.post('/pair', headers=self.headers, json={'plan_ids': ['b']}).status_code, 503)
        self.assertEqual(self.selection.read()['plans'][0]['plan_id'], 'a')
        self.assertFalse(self.pairing.window_active())

    def test_csrf_and_host_rejected_before_read(self):
        for headers in [{}, {**self.headers, 'Origin': 'https://evil.example'}, {**self.headers, 'Host': 'evil.example'}, {**self.headers, 'Sec-Fetch-Site': 'cross-site'}]:
            self.assertEqual(self.client.post('/pair', headers=headers, json={'plan_ids': ['a']}).status_code, 403)
        self.assertEqual(self.usb_calls, 0)
        self.assertEqual(self.selection.read()['plans'], [])

    def test_phone_only_reads_authenticated_selected_collection(self):
        self.selection.replace(read_selection(self.db, ['a', 'b']))
        with TestClient(create_app(self.pairing, collection=self.selection, read_only=True), base_url='https://127.0.0.1') as phone:
            self.assertEqual(phone.get('/sync/collection').status_code, 401)
            token = self.pairing.pair(self.pairing.open_window())
            headers = {'Authorization': 'Bearer ' + token}
            result = phone.get('/sync/collection', headers=headers)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.headers['cache-control'], 'no-store')
            self.assertEqual([p['plan_id'] for p in result.json()['plans']], ['a', 'b'])
            self.assertEqual(phone.put('/sync/collection', headers=headers, json={}).status_code, 404)
            self.assertEqual(phone.get('/api/plans', headers=headers).status_code, 404)
            self.assertEqual(phone.get('/sync/sample', headers=headers).status_code, 404)
            self.assertEqual(phone.put('/sync/sample', headers=headers, json={}).status_code, 404)
            self.pairing.revoke()
            self.assertEqual(phone.get('/sync/collection', headers=headers).status_code, 401)


if __name__ == '__main__':
    unittest.main()

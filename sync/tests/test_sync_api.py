import tempfile
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from server.app import create_app
from server.pairing import Pairing
from server.store import Store

class SyncApiTests(unittest.TestCase):
 def test_authenticated_update_retry_conflict_and_version(self):
  with tempfile.TemporaryDirectory() as directory:
   pairing=Pairing(); store=Store(str(Path(directory)/'synthetic.db'))
   with TestClient(create_app(pairing,store),base_url='https://testserver') as client:
    self.assertEqual(client.get('/sync/sample').status_code,401)
    token=pairing.pair(pairing.open_window()); headers={'Authorization':'Bearer '+token}
    plan=client.get('/sync/sample',headers=headers).json()
    body={'protocol_version':1,'base_revision':plan['revision'],'request_id':'request_000000001','fields':{'time':'10:00','description':'合成更新'}}
    first=client.put('/sync/sample',headers=headers,json=body)
    self.assertEqual(first.status_code,200)
    self.assertEqual(client.put('/sync/sample',headers=headers,json=body).json(),first.json())
    body['request_id']='request_000000002'
    self.assertEqual(client.put('/sync/sample',headers=headers,json=body).status_code,409)
    body['protocol_version']=2
    self.assertEqual(client.put('/sync/sample',headers=headers,json=body).status_code,422)
    pairing.revoke()
    self.assertEqual(client.get('/sync/sample',headers=headers).status_code,401)

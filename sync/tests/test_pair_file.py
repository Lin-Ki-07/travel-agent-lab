import tempfile, unittest, json
from pathlib import Path
from server.pairing import Pairing
from server.pair_file import write_pair_file
from server.tls_identity import create_identity
class PairFileTests(unittest.TestCase):
 def test_file_has_one_use_secret_and_no_private_key(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory); cert,_,_=create_identity(root/'tls'); pairing=Pairing(); path=root/'pair.json'
   pin=write_pair_file(path,pairing,cert,'https://127.0.0.1:8443')
   payload=json.loads(path.read_text(encoding='utf-8'))
   self.assertEqual(payload['confirmedSha256'],pin)
   self.assertNotIn('PRIVATE KEY',path.read_text(encoding='utf-8'))
   self.assertTrue(pairing.authorized(pairing.pair(payload['secret'])))
   with self.assertRaises(FileExistsError):write_pair_file(path,pairing,cert,'https://127.0.0.1:8443')

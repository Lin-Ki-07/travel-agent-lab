import json
import re
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from server.pairing import Pairing, PairingRejected
from server.pair_portal import create_portal, make_payload, make_svg
from server.tls_identity import create_identity


class PairPortalTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.root=Path(self.directory.name)
        self.cert,_,_=create_identity(self.root)
        self.pairing=Pairing()
        self.origin='http://127.0.0.1:12345'
        self.client=TestClient(create_portal(self.pairing,self.cert,'https://127.0.0.1:8443',12345),base_url=self.origin)
        page=self.client.get('/')
        nonce=re.search('nonce="([A-Za-z0-9_-]+)"',page.text).group(1)
        self.headers={'Origin':self.origin,'X-Pair-CSRF':nonce}

    def tearDown(self):
        self.client.close()
        self.directory.cleanup()

    def test_generation_is_explicit_no_store_and_svg(self):
        self.assertFalse(self.pairing.window_active())
        self.assertEqual(self.client.get('/pair').status_code,405)
        result=self.client.post('/pair',headers=self.headers)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.headers['cache-control'],'no-store')
        self.assertIn("frame-ancestors 'none'",result.headers['content-security-policy'])
        self.assertIn('<svg',result.json()['svg'])
        self.assertNotIn('secret',result.json())
        self.assertTrue(self.pairing.window_active())
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),['server.key','server.pem'])

    def test_cross_origin_csrf_and_rebinding_rejected(self):
        for headers in [{},{'Origin':'https://example.com','X-Pair-CSRF':self.headers['X-Pair-CSRF']},
                        {**self.headers,'Host':'evil.example:12345'},
                        {**self.headers,'Sec-Fetch-Site':'cross-site'},
                        {**self.headers,'X-Pair-CSRF':'wrong'}]:
            self.assertEqual(self.client.post('/pair',headers=headers).status_code,403)
        self.assertFalse(self.pairing.window_active())
        self.assertEqual(self.client.get('/',headers={'Host':'evil.example:12345'}).status_code,403)

    def test_new_qr_invalidates_old_and_new_is_one_use(self):
        old=make_payload(self.pairing,self.cert,'https://127.0.0.1:8443')
        new=make_payload(self.pairing,self.cert,'https://127.0.0.1:8443')
        with self.assertRaises(PairingRejected):self.pairing.pair(old['secret'])
        token=self.pairing.pair(new['secret'])
        self.assertTrue(self.pairing.authorized(token))
        with self.assertRaises(PairingRejected):self.pairing.pair(new['secret'])
        self.assertFalse(self.client.post('/status',headers=self.headers).json()['active'])

    def test_expiry_and_attempt_limit(self):
        now=[0]
        pairing=Pairing(clock=lambda:now[0])
        payload=make_payload(pairing,self.cert,'https://127.0.0.1:8443')
        now[0]=180
        self.assertFalse(pairing.window_active())
        with self.assertRaises(PairingRejected):pairing.pair(payload['secret'])
        payload=make_payload(pairing,self.cert,'https://127.0.0.1:8443')
        for _ in range(5):
            with self.assertRaises(PairingRejected):pairing.pair('wrong')
        self.assertFalse(pairing.window_active())
        with self.assertRaises(PairingRejected):pairing.pair(payload['secret'])

    def test_payload_no_private_material_and_fits_qr(self):
        payload=make_payload(self.pairing,self.cert,'https://127.0.0.1:8443')
        self.assertNotIn('PRIVATE KEY',json.dumps(payload))
        self.assertEqual(set(payload),{'format','computerName','address','certificatePem','confirmedSha256','secret','expiresAt'})
        svg=make_svg(payload)
        self.assertNotIn('<script',svg)
        self.assertNotIn('<image',svg)


if __name__=='__main__':unittest.main()

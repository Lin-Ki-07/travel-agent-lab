import concurrent.futures
import unittest
from server.pairing import Pairing, PairingRejected


class PairingTests(unittest.TestCase):
    def test_one_use_and_revoke(self):
        pairing = Pairing()
        secret = pairing.open_window()
        token = pairing.pair(secret)
        self.assertTrue(pairing.authorized(token))
        self.assertFalse(pairing.authorized('wrong'))
        self.assertFalse(pairing.authorized(None))
        with self.assertRaises(PairingRejected):
            pairing.pair(secret)
        pairing.revoke()
        self.assertFalse(pairing.authorized(token))

    def test_expiry_and_new_window(self):
        now = [0]
        pairing = Pairing(lambda: now[0])
        old = pairing.open_window()
        now[0] = 180
        with self.assertRaises(PairingRejected):
            pairing.pair(old)
        new = pairing.open_window()
        with self.assertRaises(PairingRejected):
            pairing.pair(old)
        self.assertTrue(pairing.authorized(pairing.pair(new)))

    def test_attempt_limit(self):
        pairing = Pairing()
        secret = pairing.open_window()
        for _ in range(5):
            with self.assertRaises(PairingRejected):
                pairing.pair('wrong')
        with self.assertRaises(PairingRejected):
            pairing.pair(secret)

    def test_concurrent_pairing_has_one_winner(self):
        pairing = Pairing()
        secret = pairing.open_window()
        def attempt(_):
            try:
                return pairing.pair(secret)
            except PairingRejected:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            tokens = [x for x in pool.map(attempt, range(8)) if x]
        self.assertEqual(len(tokens), 1)
        self.assertTrue(pairing.authorized(tokens[0]))

    def test_restart_invalidates_credentials(self):
        pairing = Pairing()
        token = pairing.pair(pairing.open_window())
        self.assertFalse(Pairing().authorized(token))


if __name__ == '__main__':
    unittest.main()

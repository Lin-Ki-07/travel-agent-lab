"""Synthetic pairing core. No network, dotenv, business imports, or secret logging."""
import hashlib
import hmac
import secrets
import threading
import time


class PairingRejected(Exception):
    pass


class Pairing:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._pair_hash = None
        self._expires = 0
        self._attempts = 0
        self._device_hash = None

    @staticmethod
    def _digest(value):
        return hashlib.sha256(value.encode('utf-8')).digest()

    def open_window(self):
        with self._lock:
            secret = secrets.token_urlsafe(32)
            self._pair_hash = self._digest(secret)
            self._expires = self._clock() + 180
            self._attempts = 0
            return secret

    def pair(self, secret):
        with self._lock:
            if self._pair_hash is None or self._clock() >= self._expires or self._attempts >= 5:
                raise PairingRejected('Pairing unavailable')
            self._attempts += 1
            if not isinstance(secret, str) or len(secret) > 128 or not hmac.compare_digest(self._digest(secret), self._pair_hash):
                raise PairingRejected('Pairing unavailable')
            token = secrets.token_urlsafe(32)
            self._device_hash = self._digest(token)
            self._pair_hash = None
            return token

    def authorized(self, token):
        with self._lock:
            return (isinstance(token, str) and len(token) <= 128 and self._device_hash is not None
                    and hmac.compare_digest(self._digest(token), self._device_hash))

    def window_active(self):
        with self._lock:
            return self._pair_hash is not None and self._clock() < self._expires and self._attempts < 5

    def revoke(self):
        with self._lock:
            self._device_hash = None
            self._pair_hash = None

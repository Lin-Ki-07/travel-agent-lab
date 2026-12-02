import socket
import ssl
import tempfile
import threading
import unittest
from server.tls_identity import create_identity


class TlsTests(unittest.TestCase):
    def handshake(self, cert, key, trust, hostname):
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.minimum_version = ssl.TLSVersion.TLSv1_2
        server_context.load_cert_chain(cert, key)
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        listener.settimeout(5)
        def serve():
            try:
                connection, _ = listener.accept()
                with connection:
                    try:
                        with server_context.wrap_socket(connection, server_side=True) as secured:
                            secured.sendall(b'ok')
                    except ssl.SSLError:
                        pass
            finally:
                listener.close()
        thread = threading.Thread(target=serve)
        thread.start()
        client_context = ssl.create_default_context(cafile=str(trust))
        try:
            with socket.create_connection(listener.getsockname(), timeout=5) as connection:
                with client_context.wrap_socket(connection, server_hostname=hostname) as secured:
                    return secured.recv(2)
        finally:
            thread.join(timeout=6)

    def test_real_tls_trust_and_endpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            cert, key, fingerprint = create_identity(directory)
            self.assertEqual(len(fingerprint), 64)
            self.assertEqual(self.handshake(cert, key, cert, '127.0.0.1'), b'ok')
            with self.assertRaises(ssl.SSLCertVerificationError):
                self.handshake(cert, key, cert, '127.0.0.2')
            with tempfile.TemporaryDirectory() as other:
                other_cert, _, _ = create_identity(other)
                with self.assertRaises(ssl.SSLCertVerificationError):
                    self.handshake(cert, key, other_cert, '127.0.0.1')

    def test_no_rotation_or_lan_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            create_identity(directory)
            with self.assertRaises(FileExistsError):
                create_identity(directory)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                create_identity(directory, ('192.168.1.2',))


if __name__ == '__main__':
    unittest.main()

"""Explicit local development identity; never silently rotate an existing key."""
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def create_identity(directory, addresses=('127.0.0.1',), *, approved_lan=False):
    addresses = tuple(ip_address(value) for value in addresses)
    if not addresses or any(not (address.is_loopback or (approved_lan and address.version == 4 and (address in __import__('ipaddress').ip_network('10.0.0.0/8') or address in __import__('ipaddress').ip_network('172.16.0.0/12') or address in __import__('ipaddress').ip_network('192.168.0.0/16')))) for address in addresses):
        raise ValueError('Explicit approval required for RFC1918 identity')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    cert_path, key_path = directory / 'server.pem', directory / 'server.key'
    if cert_path.exists() or key_path.exists():
        raise FileExistsError('Existing identity must not be overwritten')
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Travel Lab local experiment')])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(days=7))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(a) for a in addresses]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    # Exclusive creation protects existing identities even if another process races us.
    with key_path.open('xb') as stream:
        stream.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
    with cert_path.open('xb') as stream:
        stream.write(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path, cert.fingerprint(hashes.SHA256()).hex()

"""Local-only pairing file writer. Never include private keys or device tokens."""
import json
import time
from cryptography import x509
from cryptography.hazmat.primitives import hashes


def write_pair_file(path, pairing, cert_path, address, computer_name='旅行电脑'):
    cert=x509.load_pem_x509_certificate(cert_path.read_bytes())
    fingerprint=cert.fingerprint(hashes.SHA256()).hex()
    payload={'format':'travel-lab-pair-v1','computerName':computer_name,'address':address,
             'certificatePem':cert_path.read_text(encoding='ascii'),'confirmedSha256':fingerprint,
             'secret':pairing.open_window(),'expiresAt':int(time.time()*1000)+180000}
    try:
        with path.open('x',encoding='utf-8') as stream:
            json.dump(payload,stream,ensure_ascii=False)
    except Exception:
        pairing.revoke()
        raise
    return fingerprint

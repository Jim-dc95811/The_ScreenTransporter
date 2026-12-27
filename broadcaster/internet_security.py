"""Ephemeral paired HTTPS identity and single-receiver lease."""
import base64
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import ssl
import tempfile
import threading
import time
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID


class InternetIdentity:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.client = None
        self.last = 0
        ip = ipaddress.IPv4Address(endpoint.split(":")[0])
        now = dt.datetime.now(dt.timezone.utc)
        ca_key = ec.generate_private_key(ec.SECP256R1())
        key = ec.generate_private_key(ec.SECP256R1())
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ScreenTransporter session authority")])
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(ip))])
        def builder(subject, issuer, public_key):
            return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                    .public_key(public_key).serial_number(x509.random_serial_number())
                    .not_valid_before(now-dt.timedelta(days=1)).not_valid_after(now+dt.timedelta(days=30)))
        ca = (builder(ca_name, ca_name, ca_key.public_key())
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
              .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
              .sign(ca_key, hashes.SHA256()))
        leaf = (builder(name, ca_name, key.public_key())
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), critical=False)
                .add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .sign(ca_key, hashes.SHA256()))
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.set_alpn_protocols(["http/1.1"])
        with tempfile.TemporaryDirectory(prefix="st-session-") as d:
            cert, private = Path(d)/"cert.pem", Path(d)/"key.pem"
            cert.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            self.context.load_cert_chain(cert, private)
        payload = {"v":1, "endpoint":endpoint, "ca":base64.b64encode(ca.public_bytes(serialization.Encoding.DER)).decode(),
                   "pin":leaf.fingerprint(hashes.SHA256()).hex(), "token":self.token}
        self.code = "STI1-"+base64.urlsafe_b64encode(json.dumps(payload,separators=(",",":")).encode()).decode()

    def authorize(self, headers):
        auth = headers.get_all("Authorization") or []
        ids = headers.get_all("X-ScreenTransporter-Client") or []
        expected = "ScreenTransporter "+self.token
        if len(auth)!=1 or not hmac.compare_digest(auth[0].encode(), expected.encode()):
            return 403
        if len(ids)!=1 or not re.fullmatch(r"[0-9a-f]{32}",ids[0]):
            return 403
        client = ids[0]
        with self.lock:
            now = time.monotonic()
            if self.client and client != self.client and now-self.last < 20:
                return 409
            self.client, self.last = client, now
        return 200

"""Local persistent TLS identity and one active receiver, without pairing."""
import datetime as dt
import ipaddress
import os
import re
import ssl
import threading
import time
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID


def identity_directory():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ScreenTransporterInternetDirect" / "broadcaster"


def create_identity(ip, file):
    """Create only the local identity; never ship or share a private key."""
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(ip))])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-dt.timedelta(days=1)).not_valid_after(now+dt.timedelta(days=5*365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None),critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]),critical=False)
            .add_extension(x509.KeyUsage(True,False,False,False,False,False,False,False,False),critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()),critical=False)
            .sign(key,hashes.SHA256()))
    # Combined PEM; local user directory only, not in the distributable.
    pem = cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
    try:
        fd=os.open(file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as f:f.write(pem);f.flush();os.fsync(f.fileno())
    except FileExistsError:
        pass


class InternetIdentity:
    def __init__(self, endpoint, directory=None):
        self.endpoint = endpoint
        self.lock = threading.Lock()
        self.client = None
        self.last = 0
        ip = ipaddress.IPv4Address(endpoint.split(":")[0])
        directory=Path(directory) if directory is not None else identity_directory()
        directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.file=directory/(str(ip)+".pem")
        if not self.file.exists():
            create_identity(ip,self.file)
        self.context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version=ssl.TLSVersion.TLSv1_2
        self.context.set_alpn_protocols(["http/1.1"])
        self.context.load_cert_chain(self.file)

    def authorize(self, headers):
        # An identifier keeps several HTTP requests from the same receiver
        # together. It is NOT a password, access credential or authentication.
        ids=headers.get_all("X-ScreenTransporter-Client") or []
        if len(ids)!=1 or not re.fullmatch(r"[0-9a-f]{32}",ids[0]):
            return 403
        client=ids[0]
        with self.lock:
            now=time.monotonic()
            if self.client and client!=self.client and now-self.last<20:
                return 409
            self.client,self.last=client,now
        return 200

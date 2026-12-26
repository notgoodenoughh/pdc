"""Выпуск отдельного комплекта PDC. Секреты не печатаются."""
import secrets
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID as EKU
from pyrage import x25519


def issue(folder, host):
    folder.mkdir(mode=0o700, exist_ok=False)
    now = datetime.now(timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PDC private " + now.strftime("%Y%m%d-%H%M"))])

    def certificate(key, subject, purpose=None):
        public = key.public_key()
        builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(name)
                   .serial_number(x509.random_serial_number()).public_key(public)
                   .not_valid_before(now - timedelta(minutes=10))
                   .not_valid_after(now + timedelta(days=360 if purpose else 365))
                   .add_extension(x509.BasicConstraints(ca=not purpose, path_length=None if purpose else 0), True)
                   .add_extension(x509.SubjectKeyIdentifier.from_public_key(public), False)
                   .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False)
                   .add_extension(x509.KeyUsage(True, False, False, False, False,
                                                not purpose, not purpose, False, False), True))
        if purpose:
            builder = builder.add_extension(x509.ExtendedKeyUsage([purpose]), False)
        if purpose == EKU.SERVER_AUTH:
            builder = builder.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address(host))]), False)
        return builder.sign(ca_key, hashes.SHA256())

    ca = certificate(ca_key, name)
    (folder / "ca.pem").write_bytes(ca.public_bytes(ser.Encoding.PEM))
    (folder / "PDC.cer").write_bytes(ca.public_bytes(ser.Encoding.DER))
    for label in ("server", "pc", "iphone"):
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PDC " + label)])
        cert = certificate(key, subject, EKU.SERVER_AUTH if label == "server" else EKU.CLIENT_AUTH)
        if label != "iphone":
            (folder / (label + ".pem")).write_bytes(cert.public_bytes(ser.Encoding.PEM))
            (folder / (label + ".key")).write_bytes(key.private_bytes(
                ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
        if label != "server":
            password = secrets.token_urlsafe(24)
            (folder / (label + ".pass")).write_text(password, encoding="ascii")
            (folder / (label + ".p12")).write_bytes(pkcs12.serialize_key_and_certificates(
                label.encode(), key, cert, None, ser.BestAvailableEncryption(password.encode())))
    # Закрытый ключ CA в файлы не записывается.


if __name__ == "__main__":
    root = Path("private/poco")
    if not (root / "tls").exists():
        issue(root / "tls", "192.168.1.10")
    if not (root / "recovery.key").exists():
        identity = x25519.Identity.generate()
        (root / "recovery.key").write_text(str(identity), encoding="ascii")
        (root / "recipient").write_text(str(identity.to_public()), encoding="ascii")
    if not (root / "owner.pass").exists():
        (root / "owner.pass").write_text(secrets.token_urlsafe(24), encoding="ascii")

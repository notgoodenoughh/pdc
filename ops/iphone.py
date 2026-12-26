"""Проверить клиентскую пару iPhone и собрать локальный профиль без пароля."""
import plistlib
import ssl
import tempfile
from pathlib import Path
from uuid import uuid4
from urllib.request import build_opener, HTTPSHandler, ProxyHandler
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates
from cryptography import x509

from control import TLS, URL


def payload(kind, label, suffix, **kwargs):
    return dict(PayloadType=kind, PayloadVersion=1, PayloadDisplayName=label,
                PayloadIdentifier="local.pdc.iphone." + suffix, PayloadUUID=str(uuid4()).upper(), **kwargs)


def main():
    root = (TLS / "PDC.cer").read_bytes()
    identity = (TLS / "iphone.p12").read_bytes()
    password = (TLS / "iphone.pass").read_bytes().strip()
    key, cert, _ = load_key_and_certificates(identity, password)
    cert.verify_directly_issued_by(x509.load_der_x509_certificate(root))
    ctx = ssl.create_default_context(cadata=root)
    with tempfile.TemporaryDirectory(dir=TLS) as temp:
        path = Path(temp) / "identity.pem"
        path.write_bytes(cert.public_bytes(ser.Encoding.PEM) + key.private_bytes(
            ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.BestAvailableEncryption(password)))
        ctx.load_cert_chain(path, password=password)
    browser = build_opener(ProxyHandler({}), HTTPSHandler(context=ctx))
    with browser.open(URL + "/login/", timeout=10) as response:
        assert response.status == 200 and b'name="password"' in response.read()
    profile = payload("Configuration", "PDC · iPhone", "profile",
        PayloadDescription="Домашний сервер PDC. Центр доверия и личный сертификат iPhone.",
        PayloadContent=[
            payload("com.apple.security.root", "PDC private", "root",
                    PayloadCertificateFileName="PDC.cer", PayloadContent=root),
            payload("com.apple.security.pkcs12", "PDC iphone", "identity",
                    PayloadCertificateFileName="iphone.p12", PayloadContent=identity)])
    target = TLS / "PDC-iPhone.mobileconfig"
    if not target.exists():
        target.write_bytes(plistlib.dumps(profile))
    assert plistlib.loads(target.read_bytes())["PayloadContent"][1]["PayloadContent"] == identity
    client_only = payload("Configuration", "PDC · личный сертификат", "clientonly",
        PayloadDescription="Вход на pdc.pero-web.ru. Без изменения корневого доверия.",
        PayloadContent=[profile["PayloadContent"][1].copy()])
    client_only["PayloadContent"][0].update(PayloadUUID=str(uuid4()).upper(),
                                            PayloadIdentifier="local.pdc.iphone.clientonly.identity")
    short = TLS / "PDC-client-only.mobileconfig"
    short.write_bytes(plistlib.dumps(client_only))
    loaded = plistlib.loads(short.read_bytes())["PayloadContent"]
    assert len(loaded) == 1 and loaded[0]["PayloadType"] == "com.apple.security.pkcs12"
    assert loaded[0]["PayloadContent"] == identity and password not in short.read_bytes()
    print("Verified iPhone mTLS, login page and profile", cert.not_valid_after_utc)


if __name__ == "__main__":
    main()

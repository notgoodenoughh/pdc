"""Проверка HTTPS PDC с ПК без пароля и чтения личных данных."""
import argparse
import http.client
import socket
import ssl
from pathlib import Path

HOST = "pdc.pero-web.ru"
PORT = 8443
TLS = Path("private/poco/tls")


def probe(target, path, auth):
    ctx = ssl.create_default_context()
    if auth:
        ctx.load_cert_chain(TLS / "pc.pem", TLS / "pc.key")
    with socket.create_connection((target, PORT), timeout=12) as sock:
        with ctx.wrap_socket(sock, server_hostname=HOST) as conn:
            request = f"GET {path} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: close\r\n\r\n"
            conn.sendall(request.encode("ascii"))
            with http.client.HTTPResponse(conn) as response:
                response.begin()
                code = response.status
                if not auth:
                    valid = code in (400, 403)
                elif path == "/login/":
                    valid = code == 200 and b'name="password"' in response.read(500000)
                else:
                    valid = code == 302 and response.getheader("Location", "").startswith("/login/")
                print(path, "с сертификатом" if auth else "без сертификата", code)
                if not valid:
                    raise RuntimeError("Неожиданный ответ шлюза")
                return conn.getpeercert(binary_form=True)


def check(target):
    cert = probe(target, "/", False)
    for path in ("/", "/login/", "/delivery/export/json/"):
        if probe(target, path, True) != cert:
            raise RuntimeError("Сертификат сервера изменился при проверке")
    print("OK HTTPS, mTLS, вход, защита экспорта без сессии")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lan", action="store_true", help="Подключаться к POCO напрямую с проверкой имени домена")
    options = parser.parse_args()
    check("192.168.1.10" if options.lan else HOST)

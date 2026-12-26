"""Проверка с ПК через mTLS без изменения деловых данных. Не печатает пароль и cookie."""
import json
from http.cookiejar import CookieJar
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request
from urllib.error import HTTPError

from control import URL, check, client
from getpass import getpass
import sys


def verify():
    check()
    if not sys.stdin.isatty():
        raise SystemExit("Для входа нужна интерактивная консоль")
    password = getpass("Пароль PDC: ")
    jar = CookieJar()
    browser = client(True)
    browser.add_handler(HTTPCookieProcessor(jar))

    def get(path):
        return browser.open(URL + path, timeout=15)

    def post(path, values):
        csrf = next(c.value for c in jar if c.name == "__Host-pdc-csrf")
        values = dict(values, csrfmiddlewaretoken=csrf)
        request = Request(URL + path, urlencode(values).encode(), {"Origin": URL, "Referer": URL + path})
        return browser.open(request, timeout=20)

    with get("/login/") as result:
        assert result.status == 200 and "no-store" in result.headers["Cache-Control"]
    with post("/login/", {"password": password}) as page:
        assert page.url == URL + "/" and b"/delivery/" in page.read()
    assert all(c.secure for c in jar)
    with get("/delivery/") as page:
        assert page.status == 200 and page.url == URL + "/delivery/"
    with get("/delivery/export/json/") as page:
        assert json.load(page)["version"] == 1
    with post("/logout/", {}) as page:
        assert page.url.startswith(URL + "/login/")
    with get("/delivery/export/json/") as page:
        assert page.url.startswith(URL + "/login/")
    print("OK owner, delivery, export, logout, session protection")


if __name__ == "__main__":
    verify()

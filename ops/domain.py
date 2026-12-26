"""Подготовка deSEC для одной зоны. Запуск из корня PDC на ПК."""
import getpass
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from control import run, pack

ZONE = "pdc.pero-web.ru"


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Откройте DNS-POCO.cmd в интерактивной консоли")
    token = getpass.getpass("Токен deSEC (вставить один раз): ").strip()
    if not token.isascii() or not token or any(c.isspace() for c in token):
        raise SystemExit("Неверный формат")
    req = Request("https://desec.io/api/v1/domains/" + ZONE + "/")
    req.add_unredirected_header("Authorization", "Token " + token)
    try:
        with urlopen(req, timeout=15) as result:
            zone = json.load(result)
    except HTTPError as exc:
        raise SystemExit(f"deSEC HTTP {exc.code}. Проверьте токен и зону.") from None
    if zone.get("name") != ZONE:
        raise SystemExit("Зона не подтверждена")
    print("Зона deSEC подтверждена:", ZONE)
    print("https://letsencrypt.org/documents/LE-SA-v1.8-July-06-2026.pdf")
    if input("Принимаете условия Let’s Encrypt для выпуска сертификата? Введите YES: ") != "YES":
        return
    archive = pack([(Path("ops") / name, name) for name in ("domain.conf", "renew.sh", "pdc-renew")])
    run("set -eu; umask 077; cd pdc; mkdir -p acme/enabled; cd acme; tar xf -; chmod 700 renew.sh", archive)
    run("set -eu; umask 077; cd pdc/acme; cat > token.new; mv token.new token", token.encode())
    print("Доступ к зоне проверен. Ключ передан по SSH. Выпуск запускается после проверки NS.")


if __name__ == "__main__":
    main()

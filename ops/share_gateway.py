"""Включать после согласования владельца, отдельно от обычного обновления приложения."""
from pathlib import Path
from control import run
from check_domain import HOST, check, probe

DOMAIN = Path("ops/domain-share.conf")
APPLY = r"""
set -eu
umask 077
cd "$HOME/pdc/acme"
root="$HOME/pdc"
conf="$root/current/gateway.conf"
test -f "$root/current/app/drive/shortcut.py"
test -s enabled/domain.conf
before=$(mktemp -d "$root/share-before-XXXXXXXX")
cp domain.conf "$before/template"
cp enabled/domain.conf "$before/active"
cat > "$before/next"
sed "s|@ROOT@|$root|g" "$before/next" > "$before/live"
sed "s|$root/acme/enabled/\\*.conf|$before/live|" "$conf" > "$before/test.conf"
grep -Fq "include $before/live;" "$before/test.conf"
nginx -t -p "$root/" -c "$before/test.conf"
echo "$before"
mv "$before/next" domain.conf
mv "$before/live" enabled/domain.conf
nginx -t -p "$root/" -c "$conf"
nginx -p "$root/" -c "$conf" -s reload
"""


def main():
    import re
    import time
    import subprocess
    try:
        path = run(APPLY, DOMAIN.read_bytes().replace(b"\r\n", b"\n")).decode().strip()
        time.sleep(2)
        check(HOST)
        for url in ("/login/", "/files/", "/files/drop/", "/files/shortcut/", "/files/1/download/"):
            probe(HOST, url, False)
        probe(HOST, "/files/shortcut/", True)
    except Exception as error:
        if isinstance(error, subprocess.CalledProcessError):
            path = error.stdout.decode().strip()
        if 'path' in locals() and re.fullmatch(r"/[a-zA-Z0-9._/-]+/share-before-[A-Za-z0-9]+", path):
            run(f"""set -eu
cd "$HOME/pdc/acme"
cp {path}/template domain.conf
cp {path}/active enabled/domain.conf
nginx -t -p "$HOME/pdc/" -c "$HOME/pdc/current/gateway.conf"
nginx -p "$HOME/pdc/" -c "$HOME/pdc/current/gateway.conf" -s reload""")
        raise
    print("Previous configuration:", path)


if __name__ == "__main__":
    main()

"""Запускать из корня PDC локальным Python. SSH без интерактивных запросов."""
import argparse
from contextlib import closing
import hashlib
import io
import os
import sqlite3
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import build_opener, HTTPSHandler, ProxyHandler

import pyrage
sys.path.insert(0, str(Path.cwd()))
from pdc import SSH, restore

ROOT = Path("private/poco")
TLS = ROOT / "tls"
URL = "https://192.168.1.10:8443"
SERVER = ("nginx.conf", "install.sh", "pdc-web", "pdc-gateway", "snapshot.py", "filevault.py", "vault.py", "autonomous.py")
SSH_CMD = [*SSH[:-1], "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3", SSH[-1]]


def run(cmd, data=b"", timeout=180):
    return subprocess.run([*SSH_CMD, cmd], input=data, stdout=subprocess.PIPE,
                          timeout=timeout, check=True).stdout


def pack(entries):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for path, dest in entries:
            if path.is_symlink() or not path.is_file():
                raise ValueError(path)
            raw = path.read_bytes()
            if path.suffix not in (".whl", ".key", ".pem", ".png", ".gz", ".wasm"):
                raw = raw.replace(b"\r\n", b"\n")
            info = tarfile.TarInfo(dest)
            info.size, info.mode = len(raw), 0o600
            archive.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def bundle():
    entries = [(p, p.as_posix()) for p in sorted(Path("app").rglob("*"))
               if p.suffix in (".html", ".py", ".js") and not p.name.startswith(".")]
    for size in (32, 180, 192):
        icon = Path("app/core/icons") / f"{size}.png"
        entries.append((icon, icon.as_posix()))
    entries.append((Path("requirements.txt"), "requirements.txt"))
    entries += [(Path("ops") / f, "ops/" + f) for f in SERVER]
    for line in Path("requirements.txt").read_text().splitlines():
        name, version = line.lower().split("==")
        wheel = next(Path("private/wheels").glob(f"{name}-{version}-*-none-any.whl"))
        entries.append((wheel, "wheels/" + wheel.name))
    data = pack(entries)
    digest = hashlib.sha256(data).hexdigest()
    archive = ROOT / (digest + ".tar")
    if not archive.exists():
        archive.write_bytes(data)
    if archive.read_bytes() != data:
        raise ValueError("Повреждён локальный архив")
    return digest, data


def prepare():
    keys = [(TLS / f, "tls/" + f) for f in ("server.pem", "server.key", "ca.pem")]
    keys.append((ROOT / "recipient", "recipient"))
    run('set -eu; umask 077; mkdir "$HOME/pdc"; cd "$HOME/pdc"; mkdir releases; tar xf -', pack(keys))


def upload(digest, data):
    path = "pdc/releases/" + digest
    result = run(f'umask 077 && mkdir {path} && cd {path} && cat > code.tar && sha256sum code.tar', data)
    if result.split()[0].decode() != digest:
        raise ValueError("Разные SHA-256")
    run(f"cd {path} && tar xf code.tar")
    print("Передано", digest)


def activate(digest):
    path = "pdc/releases/" + digest
    cmd = f'cd {path} && test ! . -ef "$HOME/pdc/current" && echo "{digest}  code.tar" | sha256sum -c - && tar xf code.tar && bash ops/install.sh {digest}'
    subprocess.run([*SSH_CMD, cmd], check=True)
    wait_ready()


def wait_ready():
    """runit подтверждает запуск процесса раньше готовности HTTP."""
    from urllib.error import HTTPError, URLError
    for attempt in range(10):
        try:
            return check()
        except HTTPError as exc:
            if exc.code not in (502, 503, 504) or attempt == 9:
                raise
        except URLError as exc:
            if not isinstance(exc.reason, (ConnectionRefusedError, TimeoutError)) or attempt == 9:
                raise
        time.sleep(2)


def owner():
    cmd = """cd pdc/current && PDC_DATA="$HOME/pdc/data" PYTHONPATH="$PWD/vendor" python -B app/manage.py shell -c 'import sys;from django.contrib.auth.models import User;assert not User.objects.exists();User.objects.create_user("owner",password=sys.stdin.read())'"""
    run(cmd, (ROOT / "owner.pass").read_bytes())


def client(auth):
    ctx = ssl.create_default_context(cafile=str(TLS / "ca.pem"))
    if auth:
        ctx.load_cert_chain(TLS / "pc.pem", TLS / "pc.key")
    return build_opener(ProxyHandler({}), HTTPSHandler(context=ctx))


def check():
    from urllib.error import HTTPError
    with client(True).open(URL + "/", timeout=8) as response:
        if "/login/" not in response.url or b'name="password"' not in response.read():
            raise ValueError("Нет страницы входа")
    try:
        client(False).open(URL + "/", timeout=8)
    except HTTPError as e:
        if e.code not in (400, 403):
            raise
    else:
        raise ValueError("Доступ без сертификата")
    print("OK HTTPS, mTLS, login")


def decrypt(source, target, fetch=None, *, inventory=None):
    from ops.filevault import recover_files
    key = pyrage.x25519.Identity.from_str((ROOT / "recovery.key").read_text().strip())
    raw = pyrage.decrypt(source.read_bytes(), [key])
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        db = Path(folder) / "snapshot.sqlite3"
        db.write_bytes(raw)
        recover_files(db, source.parent / "objects", key, fetch, inventory=inventory)
        restore(db, target)
    with closing(sqlite3.connect(target)) as db:
        if db.execute("SELECT COUNT(*) FROM django_session").fetchone()[0]:
            raise ValueError("Восстановлены сеансы")
        db.execute("SELECT id FROM delivery_shift LIMIT 1")


def backup():
    folder = ROOT / "backups"
    folder.mkdir(exist_ok=True)
    release = run('basename "$(readlink "$HOME/pdc/current")"').decode().strip()
    if len(release) != 64 or not all(c in "0123456789abcdef" for c in release):
        raise ValueError("Версия не определена")
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + release + ".age"
    target = folder / name
    data = run("python -B pdc/current/ops/snapshot.py")
    with target.open("xb") as f:
        f.write(data)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        def get_file(key, digest):
            cached = target.parent / "objects" / (key + ".age")
            if cached.exists():
                return cached.read_bytes()
            return run("age -R pdc/recipient pdc/data/objects/" + digest)
        decrypt(target, Path(temp) / "restored.sqlite3", get_file)
    target.with_suffix(".sha256").write_text(hashlib.sha256(data).hexdigest())
    print("Проверено", target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["pack", "packages", "prepare", "upload", "activate",
                                             "owner", "check", "backup", "restore"])
    parser.add_argument("--release")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--target", type=Path)
    args = parser.parse_args()
    if args.command in ("pack", "upload", "activate"):
        digest, data = bundle()
        if args.command == "pack":
            print(digest)
        elif digest != args.release:
            parser.error("Нужен SHA-256 проверенной сборки")
        elif args.command == "upload":
            upload(digest, data)
        else:
            activate(digest)
    elif args.command == "packages":
        subprocess.run([*SSH_CMD, "bash -s"], check=True,
                       input=Path("ops/packages.sh").read_text().encode())
    elif args.command == "restore":
        if not args.source or not args.target:
            parser.error("Нужны --source и --target")
        if hashlib.sha256(args.source.read_bytes()).hexdigest() != args.source.with_suffix(".sha256").read_text().strip():
            raise ValueError("Копия повреждена")
        decrypt(args.source, args.target)
    else:
        {"owner": owner, "check": check, "prepare": prepare, "backup": backup}[args.command]()


if __name__ == "__main__":
    main()

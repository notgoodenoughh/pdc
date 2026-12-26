"""Локальные операции PDC. Запускать из корня проекта."""
import argparse
import hashlib
import sqlite3
import subprocess
from contextlib import closing

from app.storage import snapshot, validate
from pathlib import Path

SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       "-o", "ConnectTimeout=8", "pdc"]


def remote(command, data=b""):
    return subprocess.run([*SSH, command], input=data, check=True,
                          stdout=subprocess.PIPE).stdout


def check():
    script = Path("check-pdc.sh").read_text(encoding="utf-8-sig")
    script += """
for tool in python3 pip pip3 git; do command -v "$tool" || echo "$tool absent"; done
if command -v python >/dev/null; then
    python -B -c 'import sqlite3; c=sqlite3.connect(":memory:"); c.execute("create table t(x)"); c.execute("insert into t values(42)"); print(sqlite3.sqlite_version,c.execute("select x from t").fetchone())'
elif command -v sqlite3 >/dev/null; then
    sqlite3 :memory: 'create table t(x); insert into t values(42); select sqlite_version(),x from t;'
else
    echo "SQLite :memory: unavailable"
fi
"""
    subprocess.run([*SSH, "bash -s"], input=script.encode(), check=True)


def restore(source, target):
    snapshot(source, target)
    with closing(sqlite3.connect(target)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='django_session'").fetchone():
            with db:
                db.execute("DELETE FROM django_session")
        validate(db)
    with target.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def transfer(data, stage=False):
    digest = hashlib.sha256(data).hexdigest()
    command = "sha256sum"
    if stage:
        name = f"pdc-{digest}.tar"
        command = f"umask 077 && mkdir {name}.incoming && cd {name}.incoming && cat > {name} && sha256sum {name}"
    if remote(command, data).split()[0].decode() != digest:
        raise ValueError("Контрольная сумма не совпала")
    print(digest)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "probe", "status"):
        commands.add_parser(action)
    for action in ("backup", "restore"):
        cmd = commands.add_parser(action)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("target", type=Path)
    stage = commands.add_parser("stage")
    stage.add_argument("--approved", required=True, help="Согласованный полный хеш коммита")
    args = parser.parse_args()
    if args.action == "check":
        check()
    elif args.action == "probe":
        transfer(bytes(range(256)) * 4096)
    elif args.action == "status":
        subprocess.run([*SSH, 'sv status "$PREFIX/var/service/pdc-web"'], check=True)
    elif args.action == "stage":
        if args.approved != subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip():
            parser.error("HEAD отличается от согласованной версии")
        files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", args.approved,
                                         "app", "requirements.txt"]).decode().splitlines()
        if "app/manage.py" not in files or "requirements.txt" not in files:
            parser.error("В HEAD нет комплекта приложения")
        transfer(subprocess.check_output(["git", "archive", "--format=tar", args.approved,
                                          "app", "requirements.txt"]), stage=True)
    elif args.action == "restore":
        print(restore(args.source, args.target))
    else:
        print(snapshot(args.source, args.target))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
    except (OSError, sqlite3.Error, ValueError) as error:
        raise SystemExit(str(error))



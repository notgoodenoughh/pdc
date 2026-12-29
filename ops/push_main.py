"""Публикация только обычных коммитов main в проверенный приватный PDC."""
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys

URL = "https://github.com/notgoodenoughh/pdc.git"
REF = "refs/heads/main"
SECRET = re.compile(rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|github_pat_[\w]{20,}|gh[pousr]_[\w]{25,}|\b\d{7,12}:[\w-]{32,}|AGE-SECRET-KEY-1[A-Z0-9]{40,}|https?://[^/\s:]+:[^/\s]+@")


def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data, timeout=60, stderr=subprocess.DEVNULL)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_target():
    require(git("remote", "get-url", "--push", "--all", "origin").decode().splitlines() == [URL],
            "Проверьте origin")
    auth = git("credential", "fill", data=b"protocol=https\nhost=github.com\npath=notgoodenoughh/pdc.git\n\n")
    token = dict(line.split(b"=", 1) for line in auth.splitlines() if b"=" in line)[b"password"]
    conn = http.client.HTTPSConnection("api.github.com", timeout=12)
    try:
        conn.request("GET", "/repos/notgoodenoughh/pdc", headers={
            "User-Agent": "pdc-source", "Authorization": b"Bearer "+token})
        response = conn.getresponse()
        require(response.status == 200, "Не подтверждены права GitHub")
        repo = json.load(response)
        require(repo["id"] == 1515473335 and repo["private"] is True and repo["permissions"]["push"],
                "Не подтверждён приватный репозиторий PDC")
    finally:
        conn.close()


def install():
    from shutil import copyfile
    hooks = Path(".git/hooks")
    target = hooks / "post-commit"
    hook = '#!/bin/sh\nexec .venv/Scripts/python.exe -I .git/hooks/pdc-push.py --push\n'
    require(not target.exists() or target.read_text() == hook, "Уже есть другой post-commit")
    hooks.mkdir(exist_ok=True)
    copyfile(__file__, hooks / "pdc-push.py")
    target.write_text(hook, encoding="utf-8", newline="\n")
    target.chmod(0o700)


def main():
    os.environ.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    if git("symbolic-ref", "-q", "HEAD").strip().decode() != REF:
        return
    verify_target()
    if "--install" in sys.argv:
        install()
    remote = git("ls-remote", "origin", REF).decode().split()[0]
    head = git("rev-parse", REF).decode().strip()
    if head == remote:
        return
    git("merge-base", "--is-ancestor", remote, head)
    commits = git("rev-list", remote+".."+head).decode().splitlines()
    for commit in commits:
        require(not SECRET.search(git("show", "-s", "--format=%B", commit)), "Секрет в сообщении")
        changes = git("diff-tree", "--no-commit-id", "--no-renames", "-m", "--root", "-r", "-z",
                      "--name-only", "--diff-filter=AMT", commit)
        for raw in changes.split(b"\0"):
            if not raw:
                continue
            name = raw.decode()
            path = Path(name)
            require(path.suffix in {".md", ".py", ".js", ".cjs", ".html", ".sh", ".cmd", ".ps1", ".conf"}
                    or name in {".gitattributes", ".gitignore", "requirements.txt", "design/pdc-tabs.png"}
                    or (name.startswith("app/core/icons/") and path.suffix == ".png"), "Неожиданный тип файла")
            require(not set(name.lower().split("/")) & {"private", "data", "secrets", "backups", "exports", ".env"},
                    "Приватный каталог")
            blob = git("cat-file", "blob", commit+":"+name)
            require(not SECRET.search(blob), "Возможный секрет в изменениях")
    print("Проверено коммитов:", len(commits))
    if "--push" in sys.argv:
        git("-c", "push.followTags=false", "push", "--no-follow-tags", "origin", head+":"+REF)
        require(git("ls-remote", "origin", REF).decode().split()[0] == head, "Не подтверждена отправка")
        print("GitHub main", head[:10])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("PDC: отправка отложена.", str(exc) if type(exc) is ValueError else type(exc).__name__, file=sys.stderr)
        sys.exit(1)

"""В GitHub Releases передаётся только зашифрованная копия."""
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

REPO = "notgoodenoughh/pdc-vault"
API = "https://api.github.com/repos/" + REPO


def credential():
    if os.name != "nt":
        return (Path.home() / "pdc/vault.token").read_text().strip()
    result = subprocess.check_output(["git", "credential", "fill"],
        env=dict(os.environ, GCM_INTERACTIVE="Never", GIT_TERMINAL_PROMPT="0"),
        input=b"protocol=https\nhost=github.com\nusername=notgoodenoughh\n\n")
    return dict(line.split(b"=", 1) for line in result.splitlines() if b"=" in line)[b"password"].decode()


def send(name, data, *, object_id=None):
    if not name.endswith(".age") or not data.startswith(b"age-encryption.org/v1"):
        raise ValueError("Требуется файл age")
    token = credential()

    def request(url, payload=None, binary=False):
        if not url.startswith((API, "https://uploads.github.com/repos/" + REPO + "/")):
            raise ValueError("Неверный адрес")
        req = Request(url, data=payload)
        req.add_unredirected_header("Authorization", "Bearer " + token)
        req.add_header("Accept", "application/octet-stream" if binary else "application/vnd.github+json")
        if payload:
            req.add_header("Content-Type", "application/octet-stream" if payload == data else "application/json")
        with urlopen(req, timeout=300 if object_id else 40) as response:
            return response.read() if binary else json.load(response)

    repo = request(API)
    if repo["id"] != 1512842057 or not repo["private"]:
        raise ValueError("Хранилище не подтверждено")
    digest = hashlib.sha256(data).hexdigest()
    tag = "backup-" + name[:16] + "-" + digest[:10]
    if object_id:
        import re
        if not re.fullmatch("[0-9a-f]{32}", object_id) or name != object_id + ".age":
            raise ValueError("Неверный номер объекта")
        tag = "object-" + object_id
    try:
        release = request(API + "/releases/tags/" + tag)
    except HTTPError as exc:
        if exc.code != 404:
            raise
        release = request(API + "/releases", json.dumps({
            "tag_name": tag, "name": tag, "body": "SHA-256 " + digest,
            "make_latest": "false"}).encode())
    asset = next((a for a in release["assets"] if a["name"] == name), None)
    if not asset:
        asset = request(release["upload_url"].split("{")[0] + "?name=" + name, data)
    downloaded = request(API + "/releases/assets/" + str(asset["id"]), binary=True)
    if object_id:
        if release.get("body") != "SHA-256 " + hashlib.sha256(downloaded).hexdigest():
            raise ValueError("Ошибка проверки внешнего файла")
    if hashlib.sha256(downloaded).hexdigest() != digest:
        raise ValueError("Ошибка проверки GitHub")
    return downloaded, release["html_url"]


def sync():
    from control import ROOT, decrypt
    for marker in sorted((ROOT / "backups").glob("*.sha256")):
        path = marker.with_suffix(".age")
        done = marker.with_suffix(".verified")
        if done.exists():
            continue
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != marker.read_text().strip():
            raise ValueError("Локальная копия повреждена")
        # До публикации индекса проверяем наличие файлов, загруженных самим POCO.
        from verify_vault import fetch_object
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            check = Path(folder) / "check.age"
            check.write_bytes(data)
            decrypt(check, Path(folder) / "check.sqlite3", fetch_object)
        downloaded, link = send(path.name, data)
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            file = Path(folder) / "download.age"
            file.write_bytes(downloaded)
            decrypt(file, Path(folder) / "restored.sqlite3", fetch_object)
        done.write_text(link)
        print(link)


if __name__ == "__main__":
    sync()

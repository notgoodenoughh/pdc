"""Независимо скачать последний выпуск POCO и проверить восстановление на ПК."""
import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

from control import ROOT, decrypt, run
from vault import API, credential


def fetch(endpoint, binary=False):
    request = Request(API + endpoint)
    request.add_unredirected_header("Authorization", "Bearer " + credential())
    if binary:
        request.add_header("Accept", "application/octet-stream")
    with urlopen(request, timeout=300 if binary else 40) as response:
        return response.read() if binary else json.load(response)


def github_state():
    repo = fetch("")
    if repo.get("id") != 1512842057 or repo.get("private") is not True:
        raise ValueError("Неверное хранилище")
    candidates = []
    page = 1
    while True:
        items = fetch(f"/releases?per_page=100&page={page}")
        for item in items:
            if item["draft"] or item["prerelease"]:
                continue
            match = re.fullmatch(r"SHA-256 ([0-9a-f]{64})", item.get("body") or "")
            if not match:
                continue
            digest = match[1]
            for asset in item["assets"]:
                name = asset["name"]
                if (asset["state"] == "uploaded" and
                        re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{64}\.age", name) and
                        item["tag_name"] == "backup-" + name[:16] + "-" + digest[:10]):
                    candidates.append((name, digest))
        if len(items) < 100:
            break
        page += 1
    if not candidates:
        raise ValueError("Не найдены завершённые копии POCO")
    name, digest = max(candidates)
    print("Снимок UTC", name[:16])
    return {"name": name, "sha256": digest}


def fetch_object(key, digest):
    release = fetch("/releases/tags/object-" + key)
    asset = next(a for a in release["assets"] if a["name"] == key + ".age")
    data = fetch("/releases/assets/" + str(asset["id"]), binary=True)
    if release["body"] != "SHA-256 " + hashlib.sha256(data).hexdigest():
        raise ValueError("Повреждение внешнего объекта")
    return data


def verify(without_phone=False, target=None):
    state = github_state() if without_phone else json.loads(run("cat pdc/auto/success.json"))
    digest = state["sha256"]
    name = state["name"]
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{64}\.age", name):
        raise ValueError("Неверное имя")
    tag = "backup-" + name[:16] + "-" + digest[:10]
    release = fetch("/releases/tags/" + tag)
    asset = next(a for a in release["assets"] if a["name"] == name)
    data = fetch("/releases/assets/" + str(asset["id"]), binary=True)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Контрольная сумма не совпала")
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        path = Path(folder) / name
        path.write_bytes(data)
        decrypt(path, target or Path(folder) / "restored.sqlite3", fetch_object)
    print("Verified", release["html_url"], len(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--without-phone", action="store_true", help="Найти снимок в GitHub без SSH")
    parser.add_argument("--target", type=Path, help="Новая база в отдельном каталоге вместе с objects")
    args = parser.parse_args()
    verify(args.without_phone, args.target)

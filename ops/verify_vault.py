"""Независимо скачать последний выпуск POCO и проверить восстановление на ПК."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

if __package__:
    from .control import ROOT, decrypt, run
    from .vault import API, credential
else:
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


def object_info(key):
    item = fetch("/releases/tags/object-" + key)
    if item.get("draft") or item.get("prerelease"):
        raise ValueError("Объект не опубликован")
    asset = next((a for a in item["assets"] if a["name"] == key + ".age"
                  and a["state"] == "uploaded"), None)
    if not asset:
        raise ValueError("Отсутствует объект снимка")
    return asset["id"], item["body"]


def download_asset(info):
    asset_id, checksum = info
    payload = fetch("/releases/assets/" + str(asset_id), binary=True)
    if checksum != "SHA-256 " + hashlib.sha256(payload).hexdigest():
        raise ValueError("Повреждение внешнего объекта")
    return payload

def fetch_object(key, digest):
    return download_asset(object_info(key))


def report(stage, name, digest, count):
    if stage not in ("inventory", "restored"):
        raise ValueError("Неизвестный этап")
    data = dict(name=name, sha256=digest, objects=count, checked=datetime.now(timezone.utc).isoformat())
    run("set -eu; umask 077; cd pdc/auto; temp=$(mktemp ./check.XXXXXXXX); "
        f'cat > "$temp"; mv "$temp" {stage}.json', json.dumps(data).encode())


def verify(without_phone=False, target=None, *, report_to_phone=False):
    if without_phone and report_to_phone:
        raise ValueError("Для передачи результата нужен SSH")
    state = github_state() if without_phone else json.loads(run("cat pdc/auto/success.json"))
    digest = state["sha256"]
    name = state["name"]
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{64}\.age", name):
        raise ValueError("Неверное имя")
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Неверная сумма")
    tag = "backup-" + name[:16] + "-" + digest[:10]
    release = fetch("/releases/tags/" + tag)
    asset = next(a for a in release["assets"] if a["name"] == name)
    data = fetch("/releases/assets/" + str(asset["id"]), binary=True)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Контрольная сумма не совпала")
    assets = {}

    def inventory(rows):
        for key, _, _ in rows:
            assets[key] = object_info(key)
        print("Объектов в снимке", len(rows))
        if report_to_phone:
            report("inventory", name, digest, len(rows))

    def download(key, _digest):
        return download_asset(assets[key])

    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        path = Path(folder) / name
        path.write_bytes(data)
        decrypt(path, target or Path(folder) / "restored.sqlite3", download, inventory=inventory)
    if report_to_phone:
        report("restored", name, digest, len(assets))
    print("Verified", release["html_url"], len(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report-to-phone", action="store_true", help="Записать отметки проверки через SSH")
    mode.add_argument("--without-phone", action="store_true", help="Найти снимок в GitHub без SSH")
    parser.add_argument("--target", type=Path, help="Новая база в отдельном каталоге вместе с objects")
    args = parser.parse_args()
    verify(args.without_phone, args.target, report_to_phone=args.report_to_phone)

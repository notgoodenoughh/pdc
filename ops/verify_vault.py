"""Независимо скачать последний выпуск POCO и проверить восстановление на ПК."""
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
    with urlopen(request, timeout=40) as response:
        return response.read() if binary else json.load(response)


def verify():
    state = json.loads(run("cat pdc/auto/success.json"))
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
        decrypt(path, Path(folder) / "restored.sqlite3")
    print("Verified", release["html_url"], len(data))


if __name__ == "__main__":
    verify()

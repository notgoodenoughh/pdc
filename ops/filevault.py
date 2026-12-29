"""Однократная отправка неизменяемых объектов. Приватный ключ на ПК."""
import hashlib
import subprocess
from pathlib import Path


def upload_files(db, root, recipient):
    from storage import manifest, verify_file
    from vault import send

    folder = root / "auto/objects"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for key, digest, size in manifest(db):
        source = root / "data/objects" / digest
        marker = folder / (key + ".ok")
        if marker.is_file() and marker.read_text() == digest:
            continue
        verify_file(source, digest, size)
        pending = folder / (key + ".age")
        if not pending.exists():
            tmp = pending.with_suffix(".tmp")
            with tmp.open("wb") as stream:
                subprocess.run(["age", "-r", recipient, str(source)], stdout=stream, check=True)
            tmp.replace(pending)
        data = pending.read_bytes()
        returned, _ = send(pending.name, data, object_id=key)
        if returned != data:
            raise ValueError("Повреждение зашифрованного файла")
        marker.write_text(digest)
        pending.unlink()


def recover_files(db, cache, identity, fetch=None, *, inventory=None):
    """Расшифровать по одному объекту и проверить до публикации базы."""
    import pyrage
    from app.storage import manifest

    rows = manifest(db)
    if inventory is not None:
        inventory(rows)
    for key, digest, size in rows:
        ciphertext = cache / (key + ".age")
        if fetch is None:
            data = ciphertext.read_bytes()
        else:
            data = fetch(key, digest)
        raw = pyrage.decrypt(data, [identity])
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Файл не соответствует снимку")
        if fetch and not ciphertext.exists():
            cache.mkdir(mode=0o700, exist_ok=True)
            tmp = ciphertext.with_suffix(".partial")
            tmp.write_bytes(data)
            tmp.replace(ciphertext)
        objects = db.parent / "objects"
        objects.mkdir(mode=0o700, exist_ok=True)
        (objects / digest).write_bytes(raw)

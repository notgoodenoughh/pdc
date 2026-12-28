import hashlib
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing


def validate(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
        raise ValueError("Нет таблиц")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Ошибка целостности")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Нарушение внешних ключей")


def manifest(db_path):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='drive_blob'").fetchone():
            return []
        rows = db.execute("SELECT id,digest,size FROM drive_blob").fetchall()
    for key, digest, size in rows:
        if not re.fullmatch("[a-f0-9]{32}", key) or not re.fullmatch("[a-f0-9]{64}", digest) or size < 0:
            raise ValueError("Повреждён перечень файлов")
    return rows


def verify_file(path, digest, size):
    with path.open("rb") as stream:
        if path.stat().st_size != size or hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Не совпадает контрольная сумма файла")


def copy_files(db_path, source, target):
    for _, digest, size in manifest(db_path):
        target.mkdir(mode=0o700, exist_ok=True)
        dst = target / digest
        if not dst.exists():
            with tempfile.TemporaryDirectory(dir=target) as folder:
                tmp = Path(folder) / "blob"
                shutil.copyfile(source / digest, tmp)
                verify_file(tmp, digest, size)
                tmp.replace(dst)
        else:
            verify_file(dst, digest, size)


def snapshot(source, target, *, database_only=False):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        validate(src)
        target.touch(exist_ok=False, mode=0o600)
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
            validate(dst)
    if not database_only:
        try:
            copy_files(target, source.parent / "objects", target.parent / "objects")
        except Exception:
            target.unlink(missing_ok=True)
            raise
    with target.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

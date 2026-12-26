import hashlib
import sqlite3
from contextlib import closing


def validate(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
        raise ValueError("Нет таблиц")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Ошибка целостности")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Нарушение внешних ключей")


def snapshot(source, target):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        validate(src)
        target.touch(exist_ok=False, mode=0o600)
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
            validate(dst)
    with target.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

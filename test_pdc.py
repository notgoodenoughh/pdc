import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pdc import restore, snapshot


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "база.sqlite3"
        self.copy = self.db.with_name("copy.sqlite3")

    def test_restore_committed_only(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("pragma journal_mode=wal")
            db.execute("create table shifts(amount integer)")
            db.execute("insert into shifts values(160000)")
            db.commit()
            db.execute("insert into shifts values(60000)")
            snapshot(self.db, self.copy)
        restored = self.db.with_name("restored.sqlite3")
        snapshot(self.copy, restored)
        with closing(sqlite3.connect(restored)) as db:
            self.assertEqual(db.execute("select * from shifts").fetchall(), [(160000,)])
        with self.assertRaises(FileExistsError):
            snapshot(self.copy, self.db)

    def test_separate_objects_required_for_restore(self):
        data = b"synthetic object"
        digest = hashlib.sha256(data).hexdigest()
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE drive_blob(id TEXT, digest TEXT, size INTEGER)")
            db.execute("INSERT INTO drive_blob VALUES(?,?,?)", ("a"*32, digest, len(data)))
            db.commit()
        source = self.db.parent / "objects" / digest
        source.parent.mkdir()
        source.write_bytes(data)
        backup = self.db.parent / "backup" / self.copy.name
        backup.parent.mkdir()
        snapshot(self.db, backup)
        target = self.db.parent / "recovery" / self.copy.name
        target.parent.mkdir()
        obj = backup.parent / "objects" / digest
        obj.write_bytes(data[::-1])
        with self.assertRaises(ValueError):
            restore(backup, target)
        self.assertFalse(target.exists())
        obj.unlink()
        with self.assertRaises(FileNotFoundError):
            restore(backup, target)
        self.assertFalse(target.exists())
        obj.write_bytes(data)
        restore(backup, target)
        self.assertEqual((target.parent / "objects" / digest).read_bytes(), data)

    def test_corrupt(self):
        self.db.write_bytes(b"broken database" * 100)
        with self.assertRaises(sqlite3.DatabaseError):
            snapshot(self.db, self.copy)
        self.assertFalse(self.copy.exists())

    def test_invalid_reference(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
                pragma foreign_keys=off;
                create table shifts(id integer primary key);
                create table items(id references shifts);
                insert into items values(1);
            """)
        with self.assertRaises(ValueError):
            snapshot(self.db, self.copy)

    def test_django_sqlite(self):
        from django.conf import settings
        from django.db import connection
        import django
        if not settings.configured:
            settings.configure(DATABASES={"default": {
                "ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}})
            django.setup()
        with connection.cursor() as cursor:
            cursor.execute("select %s + %s", [160000, 60000])
            self.assertEqual(cursor.fetchone(), (220000,))

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pdc import snapshot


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

"""Внешний архив в памяти, временный ключ и отдельная база."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pyrage
from ops import control, verify_vault as vault


class Frequency(unittest.TestCase):
    def test_twelve_hours(self):
        from ops import autonomous
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"auto").mkdir()
            (root/"current").mkdir()
            state = root/"auto"/"success.json"
            state.touch()
            with patch.object(autonomous, "transfer") as transfer:
                with patch("time.time", return_value=state.stat().st_mtime+43199):
                    autonomous.run_copy(root, False)
                    transfer.assert_not_called()
                with patch("time.time", return_value=state.stat().st_mtime+43200):
                    autonomous.run_copy(root, False)
                    transfer.assert_called_once()
            self.assertFalse((root/"auto"/"copy.running").exists())


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        key = pyrage.x25519.Identity.generate()
        (root / "recovery.key").write_text(str(key))
        db_file = root / "example.db"
        raw = b"example document"
        self.digest = hashlib.sha256(raw).hexdigest()
        with closing(sqlite3.connect(db_file)) as db, db:
            db.executescript("""CREATE TABLE drive_blob(id, digest, size);
                CREATE TABLE delivery_shift(id);
                CREATE TABLE django_session(id);
                INSERT INTO django_session VALUES(1);""")
            db.execute("INSERT INTO drive_blob VALUES(?,?,?)", ("a"*32, self.digest, len(raw)))
        self.objects = {i: pyrage.encrypt(data, [key.to_public()])
                        for i, data in enumerate((db_file.read_bytes(), raw))}
        self.name = "20261228T120000Z-" + "a"*64 + ".age"
        self.state = dict(name=self.name, sha256=hashlib.sha256(self.objects[0]).hexdigest())
        self.reports = []
        self.target = root / "restored.db"
        for mock in (patch.object(vault, "ROOT", root), patch.object(control, "ROOT", root),
                     patch.object(vault, "run", self.run_ssh), patch.object(vault, "fetch", self.get)):
            mock.start()
            self.addCleanup(mock.stop)

    def run_ssh(self, cmd, data=None):
        if not data:
            return json.dumps(self.state)
        self.reports.append((cmd, json.loads(data)))

    def get(self, url, binary=False):
        if binary:
            return self.objects[int(url.split("/")[-1])]
        i = int("/object-" in url)
        name = "a"*32 + ".age" if i else self.name
        assets = [dict(id=i, name=name, state="uploaded")] if i in self.objects else []
        return dict(assets=assets, body="SHA-256 " + hashlib.sha256(self.objects.get(i, b"")).hexdigest(),
                    html_url="test")

    def test_roundtrip(self):
        vault.verify(target=self.target, report_to_phone=True)
        self.assertEqual((self.root / "objects" / self.digest).read_bytes(), b"example document")
        self.assertEqual(len(self.reports), 2)
        self.assertIn("restored.json", self.reports[1][0])
        self.assertEqual(set(self.reports[1][1]), {"checked", "objects", "name", "sha256"})
        with closing(sqlite3.connect(self.target)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM django_session").fetchone()[0], 0)

    def test_unavailable_missing_then_damaged(self):
        with patch.object(vault, "fetch", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            vault.verify(target=self.target, report_to_phone=True)
        del self.objects[1]
        with self.assertRaises(ValueError):
            vault.verify(target=self.target, report_to_phone=True)
        self.assertFalse(self.reports)
        self.objects[1] = b"corrupt"
        with self.assertRaises(pyrage.DecryptError):
            vault.verify(target=self.target, report_to_phone=True)
        self.assertEqual(len(self.reports), 1)
        self.assertIn("inventory.json", self.reports[0][0])
        self.assertFalse(self.target.exists())

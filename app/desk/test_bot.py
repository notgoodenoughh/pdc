from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch

from django.test import TestCase
from .models import Memo, Task
import sys
import unittest
root = Path(__file__).resolve().parents[2]
if not (root / "ops/bot.py").exists():
    raise unittest.SkipTest("Интеграционные проверки выполняются из полного проекта на ПК")
sys.path.insert(0, str(root))
from ops import bot
from pdc import restore, snapshot
sys.path.pop(0)


class BotTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        patcher = patch.object(bot, "BASE", Path(temp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        bot.store(bot.BASE / "pair.json", {"code":"abc", "expires":100})
        self.state = {}

    def message(self, text, uid=7, kind="private", number=1, **kw):
        return {"update_id":number, "message":{"from":{"id":uid, "is_bot":False},
            "chat":{"id":uid, "type":kind}, "text":text, "message_id":number, **kw}}

    @patch.object(bot, "download")
    def test_access_before_media(self, download):
        state = {"owner":7,"bound":1}
        for msg in [self.message("", number=2, uid=9, voice={"file_id":"x"}),
                    self.message("", number=3, kind="group", video_note={"file_id":"x"}),
                    self.message("", number=4, audio={"file_id":"x","duration":61})]:
            bot.handle(msg,state,500)
        download.assert_not_called()

    def test_pair(self):
        for msg in [self.message("/start abc", kind="group"), self.message("/start ab"),
                    self.message("/start abc", forward_origin={}), self.message("/start я")]:
            self.assertIsNone(bot.handle(msg, self.state, 10))
        self.assertIsNone(bot.handle(self.message("/start abc"), self.state, 100))
        self.assertFalse(self.state)
        self.assertTrue(bot.handle(self.message("/start abc"), self.state, 50))
        self.assertIsNone(bot.handle(self.message("другое", uid=8, number=2), self.state, 55))
        self.assertIsNone(bot.handle(self.message("текст", kind="group", number=2), self.state, 55))
        self.assertFalse(Memo.objects.exists())
        for _ in range(2):
            self.assertTrue(bot.handle(self.message("заметка", number=2), self.state, 55))
        self.assertEqual(Memo.objects.get().text, "заметка")

    @patch.object(bot, "api")
    def test_reminders(self, api):
        Task.objects.create(title="Приватное название", due="2026-03-01")
        state = {"owner":7}
        for hour in (1, 5, 6, 21):
            bot.remind(state, datetime(2026,3,2,hour,tzinfo=timezone.utc))
        api.assert_called_once_with("sendMessage", chat_id=7, text="Есть задачи на сегодня.")

    @patch.object(bot, "api")
    def test_offset_after_save(self, api):
        state = {"owner":7, "bound":1}
        api.side_effect = [[self.message("тест", number=2)], TimeoutError()]
        with self.assertRaises(TimeoutError):
            bot.cycle(state)
        self.assertEqual(bot.read(bot.BASE / "state.json")["offset"], 3)
        self.assertEqual(Memo.objects.count(), 1)

    def test_restore_attachment(self):
        src, copy, dst = (bot.BASE / x for x in ["s.db", "b.db", "r.db"])
        body = bytes(range(256))*20480
        with closing(sqlite3.connect(src)) as db:
            db.executescript("create table desk_memo (filename,content blob);"
                             "create table django_session(id); insert into django_session values(1);")
            db.execute("insert into desk_memo values(?,?)", ("чек.pdf", body))
            db.commit()
        snapshot(src, copy)
        import pyrage
        key = pyrage.x25519.Identity.generate()
        encrypted = pyrage.encrypt(copy.read_bytes(), [key.to_public()])
        recovered = bot.BASE / "unpacked.sqlite3"
        recovered.write_bytes(pyrage.decrypt(encrypted, [key]))
        restore(recovered, dst)
        with closing(sqlite3.connect(dst)) as db:
            self.assertEqual(db.execute("select * from desk_memo").fetchone(), ("чек.pdf", body))
            self.assertFalse(db.execute("select * from django_session").fetchall())

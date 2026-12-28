from datetime import date
from uuid import uuid4

from django.test import TestCase, Client
from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth.models import User

from .models import Task, Memo
from garage.models import Entry
from delivery.models import Shift


class DeskTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.client.force_login(self.owner)

    def test_private(self):
        guest = Client()
        for path in ("/desk/", "/system/", "/garage/", "/desk/file/1/", "/organizer.json", "/sync/"):
            self.assertEqual(guest.get(path).status_code, 302)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.owner)
        self.assertEqual(csrf.post("/sync/", {}).status_code, 403)
        self.assertNotContains(guest.get("/capture/"), "csrfmiddlewaretoken")

    def test_link(self):
        Memo.objects.create(text="https://example.org/doc")
        Memo.objects.create(text="javascript:alert(1)")
        page = self.client.get("/desk/?inbox=1")
        self.assertContains(page, 'href="https://example.org/doc"')
        self.assertNotContains(page, 'href="javascript:')

    def test_inbox_pages(self):
        Memo.objects.bulk_create([Memo(text=f"Запись {n}") for n in range(13)])
        Task.objects.create(title="Скрытая задача")
        page = self.client.get("/desk/?inbox=1")
        self.assertNotContains(page, "Скрытая задача")
        self.assertNotContains(page, "Запись 0")
        self.assertContains(self.client.get("/desk/?inbox=1&page=2"), "Запись 0")
        self.assertContains(self.client.get("/desk/"), "Скрытая задача")

    def test_inbox_undo(self):
        memo = Memo.objects.create(text="Пример")
        url = f"/desk/process/{memo.pk}/"
        def change(revision):
            return self.client.post(url, {"revision": revision}, HTTP_ACCEPT="application/json")
        self.assertEqual(change(0).json(), {"revision": 1, "processed": True})
        self.assertEqual(change(0).status_code, 409)
        self.assertEqual(change(1).json(), {"revision": 2, "processed": False})
        self.assertEqual(self.client.post(url, {"revision": 2}).status_code, 302)

    def test_sync(self):
        for kind, fields, model in [
            ("shift", {"day": "2026-01-01", "amount": "500", "basis": "net"}, Shift),
            ("car-entry", {"kind": "fuel", "day": "2026-01-01", "paid": "100"}, Entry),
            ("memo", {"text": "скриншот"}, Memo), ("task", {"title": "Сделать"}, Task)]:
            data = dict(fields, token=str(uuid4()), revision=0, capture_type=kind)
            for _ in range(2):
                self.assertEqual(self.client.post("/sync/", data).json()["saved"], data["token"])
            self.assertEqual(model.objects.count(), 1)
        self.assertEqual(self.client.post("/sync/", dict(data, title="Другое")).status_code, 409)
        self.assertEqual(self.client.post("/sync/", dict(data, title="")).status_code, 422)

    def test_month_end(self):
        self.client.post("/desk/task/", dict(title="Платёж", due="2026-01-31", repeat="monthly",
                                            revision=0, token=uuid4()))
        for expected in [date(2026, 2, 28), date(2026, 3, 31)]:
            current = Task.objects.get(completed=None)
            for _ in range(2):
                self.client.post(f"/desk/complete/{current.pk}/", {"revision": 0})
            self.assertEqual(Task.objects.get(completed=None).due, expected)
        self.assertEqual(Task.objects.count(), 3)

    def test_import(self):
        body = "# Обслуживание\n<svg onload='x'>".encode()
        response = self.client.post("/desk/new/", dict(token=uuid4(), revision=0,
            attachment=SimpleUploadedFile("history.md", body)))
        self.assertEqual(response.status_code, 302)
        memo = Memo.objects.get()
        self.assertEqual(memo.text, body.decode())
        self.assertNotContains(self.client.get("/desk/"), "<svg onload")
        result = self.client.get(f"/desk/file/{memo.pk}/")
        self.assertIn("attachment", result["Content-Disposition"])
        self.assertEqual(b"".join(result.streaming_content), body)
        self.client.post(f"/desk/task/?memo={memo.pk}", dict(title="Обновить", token=uuid4(), revision=0))
        memo.refresh_from_db()
        self.assertTrue(memo.processed)
        self.assertEqual(Task.objects.get().source_id, memo.pk)
        self.assertNotIn("content", self.client.get("/organizer.json").json()["inbox"][0])

    def test_bot_isolated(self):
        from .telegram import accept_text, notification
        update = dict(message={"chat":dict(type="private", id=11), "from":dict(id=11, is_bot=False),
                               "message_id":10, "text":"Проверка"})
        self.assertIsNone(accept_text(update, 22))
        self.assertEqual(accept_text(update, 11), accept_text(update, 11))
        self.assertEqual(Memo.objects.count(), 1)
        self.assertNotIn("Проверка", notification(True, True))

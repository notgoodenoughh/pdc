from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from desk.models import Memo
from .models import Blob, Document, Folder
from .views import CHUNK, LIMIT


class DriveTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(self.settings(DATA=self.root))
        self.client.force_login(User.objects.create_user("owner"))
        self.token = str(uuid4())

    def upload(self, data, **extra):
        payload = dict(token=self.token, size=len(data), name="Отчёт.html", offset=0,
                       part=SimpleUploadedFile("part", data))
        return self.client.post("/files/upload/", {**payload, **extra})

    def test_partial_retry_and_dedup(self):
        data = bytes(range(256)) * (CHUNK // 256)
        self.assertIsNone(self.upload(data, size=CHUNK+3).json()["saved"])
        self.assertFalse(Document.objects.exists())
        self.assertEqual(self.upload(b"end", offset=4, size=7).status_code, 400)
        for _ in range(2):
            self.assertTrue(self.upload(b"end", offset=CHUNK, size=CHUNK+3).json()["saved"])
        obj = Document.objects.get()
        self.assertEqual((self.root / "objects" / obj.blob.digest).read_bytes(), data+b"end")
        self.assertEqual(self.upload(b"bad", offset=CHUNK, size=CHUNK+3).status_code, 400)
        self.token = str(uuid4())
        self.upload(data, size=CHUNK+3)
        self.upload(b"end", offset=CHUNK, size=CHUNK+3)
        self.assertEqual(Document.objects.count(), 1)
        self.assertEqual(Blob.objects.count(), 1)

    def test_preview_private_and_passive(self):
        image = (Path(__file__).parents[1] / "core/icons/180.png").read_bytes()
        def add(data, name):
            self.token = str(uuid4())
            pk = self.upload(data,name=name).json()["saved"]
            return f"/files/{pk}/preview/"
        url = add(image, "Фото.PNG")
        from contextlib import closing
        with closing(self.client.get(url)) as result:
            self.assertEqual(result["Content-Type"], "image/png")
            self.assertEqual(result["Content-Disposition"], "inline")
            self.assertIn("no-store", result["Cache-Control"])
            self.assertEqual(result["X-Content-Type-Options"], "nosniff")
            self.assertEqual(b"".join(result.streaming_content), image)
        self.assertEqual(self.client.get(add(b"<svg onload='x'/>","fake.png")).status_code,415)
        self.assertEqual(self.client.get(add(b"<b>x</b>","a.txt")).json()["text"],"<b>x</b>")
        self.assertEqual(self.client.get(add(b"\xff", "bad.txt")).status_code,415)
        self.assertEqual(self.client.post(url).status_code,405)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code,302)
        self.client.force_login(User.objects.create_user("other"))
        self.assertEqual(self.client.get(url).status_code,403)

    def test_download_permissions(self):
        obj = self.upload(b"<script>alert(1)</script>").json()["saved"]
        url = f"/files/{obj}/download/"
        response = self.client.get(url)
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(b"".join(response.streaming_content), b"<script>alert(1)</script>")
        response.close()
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.upload(b"anon").status_code, 302)
        self.client.force_login(User.objects.create_user("other"))
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_limits(self):
        self.assertEqual(self.upload(b"x", name="../x").status_code, 400)
        self.assertEqual(self.upload(b"x", size=LIMIT+1).status_code, 400)
        with patch("drive.views.shutil.disk_usage") as disk:
            disk.return_value.free = 20
            self.assertEqual(self.upload(b"x").status_code, 400)
        self.assertFalse(Document.objects.exists())
        self.assertTrue(self.upload(b"").json()["saved"])

    def test_move_star_search(self):
        self.upload(b"data")
        obj = Document.objects.get()
        folder = Folder.objects.create(name="Фото")
        url = f"/files/{obj.pk}/"
        payload = dict(name="Июнь.jpg", revision=0, token=str(obj.token), folder=folder.pk)
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.assertContains(self.client.post(url, payload), "Запись изменилась")
        self.assertContains(self.client.get("/files/", {"q":"ИЮНЬ", "folder":folder.pk}), "Июнь.jpg")
        self.assertNotContains(self.client.get("/files/?view=stars"), "Июнь.jpg")
        self.client.post(url+"star/", {"revision":1})
        self.assertContains(self.client.get("/files/?view=stars"), "Июнь.jpg")

    def test_failed_part_and_integrity(self):
        self.upload(b"ab", size=4)
        self.assertEqual(self.upload(b"cd", offset=2, size=4, name="other").status_code, 400)
        self.assertFalse(Document.objects.exists())
        self.upload(b"cd", offset=2, size=4)
        doc = Document.objects.get()
        (self.root / "objects" / doc.blob.digest).write_bytes(b"dcba")
        self.assertEqual(self.client.get(f"/files/{doc.pk}/download/").status_code, 404)

    def test_direct_transfer(self):
        message = Memo.objects.create(filename="Пример.pdf", content=b"original")
        url = f"/files/inbox/{message.pk}/"
        self.assertEqual(self.client.post(url, {"process_revision": 9}).status_code, 409)
        self.assertFalse(Document.objects.exists())
        with patch("drive.views.receive", side_effect=OSError):
            self.client.post(url, {"process_revision": 0})
        message.refresh_from_db()
        self.assertFalse(message.processed)
        self.assertRedirects(self.client.post(url, {"process_revision": 0}), "/desk/?inbox=1")
        self.assertEqual(self.client.post(url, {"process_revision": 0}).status_code, 409)
        self.assertEqual(Document.objects.count(), 1)
        message.refresh_from_db()
        self.assertTrue(message.processed)
        self.assertEqual(bytes(message.content), b"original")

    def test_memo(self):
        old = Memo.objects.create(filename="Чек.pdf", content=b"original")
        for _ in range(2):
            self.client.post(f"/files/inbox/{old.pk}/")
        self.assertEqual(Document.objects.get().name, old.filename)
        old.refresh_from_db()
        self.assertEqual(old.content, b"original")

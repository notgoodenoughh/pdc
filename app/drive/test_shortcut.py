import json
from pathlib import Path
from tempfile import TemporaryDirectory
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase

from .models import Document
from .shortcut import state_path


class ShareTests(TestCase):
    def test_disabled(self):
        with self.settings(ENABLE_FILE_DROP=False):
            self.assertEqual(self.client.post("/files/shortcut/", {"action":"issue"}).status_code, 404)
            self.assertEqual(self.device.get("/files/check-key/", HTTP_X_PDC_KEY=self.key).status_code, 403)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(self.settings(DATA=Path(temp.name), ENABLE_FILE_DROP=True))
        self.client.force_login(User.objects.create_user("owner"))
        self.device = Client(enforce_csrf_checks=True)
        self.key = self.issue()

    def issue(self):
        return self.client.post("/files/shortcut/", {"action":"issue"}).context["key"]

    def upload(self, key, payload=b"abc"):
        return self.device.post("/files/drop/", {
            "file": SimpleUploadedFile("Фотография.png", payload)}, HTTP_X_PDC_KEY=key)

    def test_upload_and_no_read(self):
        self.assertNotIn(self.key, state_path().read_text())
        self.assertNotContains(self.client.get("/files/shortcut/"), self.key)
        for url in ["/files/", "/files/shortcut/", "/files/1/download/", "/delivery/"]:
            self.assertEqual(self.device.get(url, HTTP_X_PDC_KEY=self.key).status_code, 302)
        self.assertEqual(self.device.get("/files/drop/", HTTP_X_PDC_KEY=self.key).status_code, 405)
        data = bytes(range(256))*28000
        for _ in range(2):
            self.assertEqual(self.upload(self.key, data).status_code, 201)
        doc = Document.objects.get()
        self.assertEqual(doc.name, "Фотография.png")
        result = self.client.get(f"/files/{doc.pk}/download/")
        self.assertEqual(b"".join(result.streaming_content), data)
        result.close()

    def test_revoke(self):
        self.assertEqual(self.client.post("/files/drop/").status_code, 403)
        self.assertEqual(self.upload("x"*43).status_code, 403)
        self.assertEqual(self.device.get("/files/check-key/", HTTP_X_PDC_KEY=self.key).status_code, 204)
        second = self.issue()
        self.assertEqual(self.upload(self.key).status_code, 403)
        self.client.post("/files/shortcut/", {"action":"disable"})
        self.assertEqual(self.upload(second).status_code, 403)
        self.assertFalse(Document.objects.exists())

    def test_quota(self):
        self.assertEqual(self.upload(self.key).status_code, 201)
        state = json.loads(state_path().read_text())
        state.update(count=100)
        state_path().write_text(json.dumps(state))
        self.assertEqual(self.upload(self.key, b"other").status_code, 429)
        self.assertEqual(Document.objects.count(), 1)

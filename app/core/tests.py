import secrets
from datetime import timedelta
from types import ModuleType
from unittest.mock import patch

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db import OperationalError
from django.http import HttpResponse
from django.test import Client, TestCase, override_settings
from django.urls import path
from django.utils import timezone

from .models import LoginWindow, Workspace
from .urls import module_routes, urlpatterns


class CoreTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = secrets.token_urlsafe(24)
        cls.user = User.objects.create_user("owner", password=cls.password)

    def test_private(self):
        for url in ("/", "/settings/", "/data/", "/data/export/csv/", "/data/export/json/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.post("/data/backup/").status_code, 302)
        self.client.force_login(User.objects.create_user("another"))
        self.assertEqual(self.client.get("/").status_code, 403)

    def test_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/login/", {"password": self.password}).status_code, 403)
        client.force_login(self.user)
        for url in ("/", "/data/backup/", "/settings/", "/logout/"):
            self.assertEqual(client.post(url).status_code, 403)

    def test_limit(self):
        for _ in range(5):
            self.assertEqual(self.client.post("/login/", {"password": "no"}).status_code, 401)
        self.assertEqual(self.client.post("/login/", {"password": self.password}).status_code, 429)
        LoginWindow.objects.update(start=timezone.now() - timedelta(minutes=6))
        self.assertRedirects(self.client.post("/login/", {"password": self.password}), "/")

    def test_revoke_and_expiry(self):
        other = Client()
        other.force_login(self.user)
        self.client.force_login(self.user)
        self.client.post("/logout/", {"all": "1"})
        self.assertEqual(other.get("/").status_code, 302)
        self.client.force_login(self.user)
        Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_conflict_and_export(self):
        self.client.force_login(self.user)
        note = "=10+1; Тест"
        form = {"revision": 0, "note": note}
        self.assertRedirects(self.client.post("/", form), "/")
        self.assertEqual(self.client.post("/", form).status_code, 409)
        response = self.client.post("/", {"revision": 0, "note": "Другой текст"})
        self.assertContains(response, "Другой текст", status_code=409)
        self.assertContains(response, note, status_code=409)
        export = self.client.get("/data/export/json/")
        self.assertEqual(export.json()["workspace"]["note"], note)
        self.assertNotContains(export, self.user.password)
        self.assertContains(self.client.get("/data/export/csv/"), "'" + note)

    def test_failed_write(self):
        self.client.force_login(self.user)
        Workspace.objects.create(pk=1)
        with patch("django.db.models.query.QuerySet.update", side_effect=OperationalError("full")):
            response = self.client.post("/", {"revision": 0, "note": "Черновик"})
        self.assertContains(response, "Черновик", status_code=503)
        self.assertEqual(Workspace.objects.get().note, "")

    def test_module(self):
        modules = (("sample", "demo", "Проверка"),)
        routes = ModuleType("sample.urls")
        routes.urlpatterns = [path("", lambda request: HttpResponse("OK"), name="home")]
        conf = ModuleType("demo_urls")
        with patch.dict("sys.modules", {"sample.urls": routes}):
            conf.urlpatterns = urlpatterns + module_routes(modules)
            with override_settings(MODULES=modules, ROOT_URLCONF=conf):
                self.assertEqual(self.client.get("/demo/").status_code, 302)
                self.client.force_login(self.user)
                self.assertContains(self.client.get("/"), 'href="/demo/"')
                self.assertContains(self.client.get("/demo/"), "OK")

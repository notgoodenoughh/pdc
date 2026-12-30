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

    def test_shared_header_without_private_offline_data(self):
        public = self.client.get("/capture/")
        self.assertTemplateUsed(public, "header.html")
        self.assertTemplateUsed(self.client.get("/login/"), "header.html")
        self.client.force_login(self.user)
        self.assertEqual(public.content, self.client.get("/capture/").content)
        for marker in ('id="pulse"', 'id="eye"', "csrfmiddlewaretoken", "/logout/"):
            self.assertNotContains(public, marker)
        for path in ("/", "/files/", "/delivery/new/", "/bills/", "/garage/", "/desk/", "/system/"):
            page = self.client.get(path)
            self.assertTemplateUsed(page, "header.html")
            self.assertContains(page, 'id="pulse"', count=1)
            self.assertContains(page, 'id="eye"', count=1)

    def test_quick_tabs(self):
        for path in ("/", "/delivery/", "/files/"):
            self.assertEqual(self.client.get(path, HTTP_X_PDC_TAB="1").status_code, 302)
        self.client.force_login(self.user)
        for path in ("/", "/delivery/", "/files/"):
            response = self.client.get(path, HTTP_X_PDC_TAB="1")
            self.assertContains(response, 'id="tabPanel"', count=1)
            self.assertIn("no-store", response["Cache-Control"])
        for path in ("/delivery/new/", "/files/?q=test", "/delivery/?period=week", "/desk/"):
            self.assertNotContains(self.client.get(path), 'id="tabPanel"')

    def test_icons(self):
        for path, size in (("/apple-touch-icon.png", 180), ("/favicon-32.png", 32), ("/icon-192.png", 192)):
            response = self.client.get(path)
            self.assertEqual(response["Content-Type"], "image/png")
            self.assertEqual(int.from_bytes(response.content[16:20], "big"), size)
        self.assertEqual(self.client.get("/favicon.ico").content[22:], self.client.get("/favicon-32.png").content)
        for url in ("/login/", "/capture/", "/sw.js"):
            self.assertContains(self.client.get(url), 'href="/apple-touch-icon-180x180.png"')
            self.assertContains(self.client.get(url), 'href="/manifest.webmanifest"')
        icons = self.client.get('/manifest.webmanifest').json()['icons']
        self.assertEqual(self.client.get(icons[0]['src']).content, self.client.get('/apple-touch-icon.png').content)

    def test_shortcut(self):
        import plistlib
        path = '/settings/PDC-shortcut.mobileconfig'
        self.assertEqual(self.client.get(path).status_code,302)
        self.client.force_login(self.user)
        response = self.client.get(path+'?url=https://example.org')
        self.assertIn('no-store',response['Cache-Control'])
        self.assertEqual(response['Content-Type'],'application/x-apple-aspen-config')
        profile = plistlib.loads(response.content)
        self.assertFalse(profile['PayloadRemovalDisallowed'])
        clip, = profile['PayloadContent']
        self.assertEqual(clip['PayloadType'],'com.apple.webClip.managed')
        self.assertEqual(clip['URL'],'https://pdc.pero-web.ru:8443/')
        self.assertTrue(clip['IsRemovable'])
        self.assertEqual(clip['Icon'],self.client.get('/apple-touch-icon.png').content)

    def test_worker_boot_assets(self):
        from .assets import urls
        worker = self.client.get("/sw.js")
        self.assertIn("no-store", worker["Cache-Control"])
        for url in urls.values():
            self.assertContains(worker, url)
        self.assertContains(self.client.get("/capture/"), urls["js"])
        self.assertContains(worker, "/capture/")
        self.assertNotContains(worker, "/delivery/")
        self.assertNotContains(worker, "/files/")

    def test_static_ui(self):
        import gzip
        from .assets import urls
        for url in urls.values():
            plain = self.client.get(url)
            packed = self.client.get(url, HTTP_ACCEPT_ENCODING="gzip, br")
            self.assertEqual(plain.status_code, 200)
            self.assertIn("immutable", packed["Cache-Control"])
            self.assertEqual(gzip.decompress(packed.content), plain.content)
            self.assertNotIn("Content-Encoding", self.client.get(url, HTTP_ACCEPT_ENCODING="gzip;q=0"))
            self.assertNotIn("sessionid", packed.cookies)
        self.client.force_login(self.user)
        self.assertIn("no-store", self.client.get("/")["Cache-Control"])

    def test_battery_warning(self):
        from .extra import pulse
        for level, state, warn in [(20, "Discharging", True), (21, "Discharging", False),
                                   (15, "Charging", False), (None, None, False)]:
            with patch("core.extra.battery_level", return_value=(level, state)):
                self.assertEqual("может отключиться" in pulse()["text"], warn)

    def test_server_pulse(self):
        url = "/system/?pulse=1"
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.user)
        with patch("core.extra.backup_status", return_value={"warning": "Копия просрочена"}):
            self.assertEqual(self.client.get(url).json()["state"], "warn")
            self.assertContains(self.client.get("/desk/"), 'data-state="warn"')
        with patch("core.extra.shutil.disk_usage") as disk:
            disk.return_value.free = 1
            self.assertEqual(self.client.get(url).json()["state"], "warn")
            disk.return_value.free = 2**32
            self.assertEqual(self.client.get(url).json()["state"], "ok")

    def test_operation_signals(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        self.client.force_login(self.user)
        url = "/system/?pulse=1"
        with TemporaryDirectory() as folder, patch("core.extra.backup_status", return_value={"warning": ""}) as status:
            auto = Path(folder) / "auto"
            auto.mkdir()
            with self.settings(VAULT_STATE=auto):
                copying = auto / "copy.running"
                copying.touch()
                reply = self.client.get(url).json()
                self.assertEqual(reply["state"], "busy")
                self.assertTrue(reply["running"])
                self.assertRegex(reply["checked"], r"^\d\d:\d\d:\d\d$")
                status.return_value = {"warning": "Копия просрочена"}
                warning = self.client.get(url).json()
                self.assertEqual(warning["state"], "warn")
                self.assertIn("Автокопирование", warning["text"])
                self.assertIn("просрочена", warning["text"])
                status.return_value = {"warning": ""}
                copying.unlink()
                update = auto.parent / "update.running"
                update.touch()
                self.assertContains(self.client.get("/system/"), "Обновление PDC")
                os.utime(update, (1, 1))
                stale = self.client.get(url).json()
                self.assertEqual(stale["state"], "warn")
                self.assertFalse(stale["running"])
                self.assertIn("не подтверждено", stale["text"])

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

class ServerStatusTests(TestCase):
    def test_expiring_stale_and_offline(self):
        import json
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from core.backup_status import backup_status
        from core.extra import pulse
        now = timezone.now()
        with TemporaryDirectory() as tmp, override_settings(VAULT_STATE=Path(tmp) / "auto"):
            auto = Path(tmp) / "auto"
            auto.mkdir()
            acme = Path(tmp) / "acme"
            (acme / "live").mkdir(parents=True)
            (acme / "live/fullchain.pem").touch()
            last = acme / "last-success"
            last.touch()
            old = (now - timedelta(days=3)).timestamp()
            os.utime(last, (old, old))
            state = dict(name=(now - timedelta(hours=13)).strftime("%Y%m%dT%H%M%SZ-") + "a"*64 + ".age",
                         sha256="d"*64, bytes=12345, change=100)
            (auto / "success.json").write_text(json.dumps(state))
            (auto / "inventory.json").write_text(json.dumps(dict(state, objects=1, checked=now.isoformat())))
            with patch("core.backup_status.expiry", return_value=now + timedelta(days=8)):
                text = pulse()["text"]
                self.assertIn("Истекает", text)
                self.assertIn("продление", text)
                self.assertIn("просрочена", text)
            info = backup_status(now, "UTC")
            self.assertTrue(info["inventory"]["current"])
            self.assertEqual(info["change"], 100)
            self.assertIsNone(info["restored"])
            (auto / "last-error").touch()
            self.client.force_login(User.objects.create_user("owner"))
            with patch("urllib.request.urlopen", side_effect=TimeoutError):
                self.assertContains(self.client.get("/system/"), "не проверено")
                self.assertEqual(self.client.get("/").status_code, 200)
                response = self.client.post("/", {"revision": 0, "note": "Сохранено локально"})
                self.assertEqual(response.status_code, 302)
                self.assertEqual(Workspace.objects.get().note, "Сохранено локально")

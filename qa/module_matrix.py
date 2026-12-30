"""Временные базы, все наборы разделов, холодный старт и возврат данных."""
import hashlib
import itertools
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
PACKAGES = ["delivery", "desk", "garage", "drive", "bills"]


def test(mode):
    os.environ["DJANGO_SETTINGS_MODULE"] = "core.settings"
    import django
    from core import settings
    if mode == "bare":
        # Отдельная пустая база без прикладных моделей, включая миграции.
        settings.INSTALLED_APPS = [p for p in settings.INSTALLED_APPS if p not in PACKAGES]
    django.setup()
    from django.core.management import call_command
    from django.test import Client
    from django.contrib.auth.models import User
    from core.dates import today
    from core.modules import active
    from core.models import Workspace
    if mode in ("seed", "bare"):
        call_command("migrate", interactive=False, verbosity=0)
        User.objects.create_user("owner")
        Workspace.objects.create(pk=1, note="Запись ядра")
    if mode == "seed":
        from desk.models import Task, Memo
        from drive.views import receive
        from bills.models import Bill, Payment
        from delivery.models import Shift
        from garage.models import Car
        Task.objects.create(title="Проверка", due=today())
        Memo.objects.create(text="Входящее", filename="a.txt", content=b"a")
        Car.objects.create()
        Shift.objects.create(day=today(), amount=345)
        doc = receive(uuid4(), "proof.pdf", None, 3, 0, b"abc")
        bill = Bill.objects.create(name="Срок", due=today(), kind="once", anchor=1, amount=30)
        Payment.objects.create(day=today(), bill=bill, receipt=doc, amount=30, before={}, after={})
    call_command("check", verbosity=0)
    client = Client(HTTP_HOST="localhost")
    assert client.get("/").status_code == 302
    client.force_login(User.objects.get(username="owner"))

    def get(path, status=200):
        response = client.get(path)
        assert response.status_code == status, (path, response.status_code, status)
        return response

    pages = [get(path).content.decode() for path in ("/", "/settings/", "/data/", "/system/", "/capture/")]
    assert "Запись ядра" in pages[0]
    assert get("/data/export/json/").json()["workspace"]["note"] == "Запись ядра"
    for package, prefix, _ in settings.MODULE_CATALOG:
        path = "/" + prefix + "/"
        response = get(path, 200 if package in active() else 404)
        if package in active():
            pages.append(response.content.decode())
    for package, prefix, _ in settings.MODULE_CATALOG:
        if package not in active():
            for page in pages:
                for attr in ('href', 'action'):
                    assert f'{attr}="/{prefix}/' not in page, (package, attr)
    for kind, package in (("memo","desk"),("task","desk"),("shift","delivery"),("car-entry","garage")):
        assert (f'value="{kind}"' in pages[4]) == (package in active())
        if package not in active():
            response = client.post("/sync/", {"capture_type":kind, "title":"x", "revision":0, "token":uuid4()})
            assert response.status_code == 409
    sys.path.insert(0, str(ROOT / "ops"))
    import bot
    from unittest.mock import patch
    if "desk" not in active():
        with patch.object(bot, "api") as api, patch.object(bot, "status"), patch.object(bot.time, "sleep"):
            bot.cycle({})
            api.assert_not_called()
    if "delivery" not in active():
        get("/voice/", 404)
        if "desk" in active():
            msg = {"chat":{"id":1,"type":"private"}, "from":{"id":1,"is_bot":False},
                   "message_id":2, "voice":{"file_id":"x"}}
            with patch.object(bot, "download") as download:
                assert "отключены" in bot.handle({"message":msg}, {"owner":1,"bound":1}, 0)
                download.assert_not_called()
        assert client.post("/voice/command/").status_code == 404
    if active() & {"desk","garage"}:
        data = get("/organizer.json").json()
        assert ("inbox" in data) == ("desk" in active())
        assert ("car" in data) == ("garage" in active())
    else:
        get("/organizer.json", 404)
    if "drive" in active():
        get("/files/?type=receipts", 200 if "bills" in active() else 404)
        assert ('href="/bills/1/' in get("/files/1/").content.decode()) == ("bills" in active())
        if "desk" not in active():
            assert client.post("/files/inbox/1/").status_code == 404
    if "bills" in active():
        month = get("/bills/month/").content
        assert (b'id="monthPlan"' in month) == ("delivery" in active())
        assert ("receipts" in get("/bills/export/").json()) == ("drive" in active())
        assert (b'proof.pdf' in get("/bills/1/").content) == ("drive" in active())
        if "drive" not in active():
            get("/bills/1/receipt/1/", 404)
    if not active():
        assert client.post("/data/backup/").status_code == 302
        backup = next((settings.DATA / "backups").glob("*.sqlite3"))
        if mode != "bare":
            digest = hashlib.sha256(b"abc").hexdigest()
            assert (backup.parent / "objects" / digest).read_bytes() == b"abc"
            with sqlite3.connect(backup) as db:
                assert db.execute("SELECT receipt_id FROM bills_payment").fetchone() == (1,)
    if mode == "restore":
        from desk.models import Task
        from delivery.models import Shift
        assert Task.objects.count() == Shift.objects.count() == 1
        assert b"".join(get("/files/1/download/").streaming_content) == b"abc"


def run():
    with tempfile.TemporaryDirectory() as root:
        env = dict(os.environ, PYTHONUTF8="1", PDC_DATA=root, PDC_MATRIX=root)
        env.pop("PDC_DISABLED_MODULES", None)
        env.pop("DJANGO_SETTINGS_MODULE", None)
        def launch(mode, disabled=None):
            options = env.copy()
            if disabled is not None:
                options["PDC_DISABLED_MODULES"] = ",".join(disabled)
            if mode == "bare":
                options["PDC_DATA"] = str(Path(root) / "bare")
            p = subprocess.run([sys.executable, __file__, mode], env=options, capture_output=True, encoding="utf-8")
            if p.returncode:
                raise RuntimeError(f"{mode} {disabled}\n{p.stderr[-1400:]}")

        launch("bare", ["*"])
        launch("seed")
        for size in range(6):
            for subset in itertools.combinations(PACKAGES, size):
                launch("probe", subset)
            print("Отключено", size, flush=True)
        for args in (["--core-only"], ["--enable","bills"], ["--disable","bills"], ["--all"]):
            subprocess.run([sys.executable, "app/manage.py", "modules", *args], env=env, cwd=ROOT,
                           check=True, stdout=subprocess.DEVNULL)
            disabled = (Path(root) / "disabled-modules.txt").read_text().strip()
            expected = set(PACKAGES) if "--all" not in args else set()
            if "--enable" in args:
                expected.remove("bills")
            assert set(filter(None, disabled.split(","))) == expected
        launch("restore")
        print("PASS bare core, 32 combinations, backup, CLI, restored data")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        run()
    elif os.environ.get("PDC_MATRIX") and Path(os.environ["PDC_DATA"]).resolve().is_relative_to(Path(os.environ["PDC_MATRIX"]).resolve()):
        test(sys.argv[1])
    else:
        raise SystemExit("Только временная база")

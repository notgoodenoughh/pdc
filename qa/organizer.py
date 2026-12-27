"""Проверка перехода и отката только на синтетической базе."""
import os
import sys
import tempfile
from pathlib import Path
from contextlib import closing
import sqlite3

sys.path.insert(0, str(Path("app").resolve()))
with tempfile.TemporaryDirectory() as temp:
    os.environ.update(PDC_DATA=temp, DJANGO_SETTINGS_MODULE="core.settings")
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from storage import snapshot
    from desk.models import Memo
    from garage.models import Car
    from delivery.models import Shift
    call_command("migrate", verbosity=0)
    Shift.objects.create(day="2026-01-01", amount=10)
    for name in ("desk", "garage"):
        call_command("migrate", name, "zero", verbosity=0)
    assert Shift.objects.get().amount == 10
    call_command("migrate", verbosity=0)
    data = os.urandom(204800)
    Memo.objects.create(text="Проверка", filename="test.pdf", content=data)
    Car.objects.create(make="Тест")
    connection.close()
    folder = Path(temp)
    snapshot(folder/"pdc.sqlite3", folder/"copy.sqlite3")
    snapshot(folder/"copy.sqlite3", folder/"restore.sqlite3")
    with closing(sqlite3.connect(folder/"restore.sqlite3")) as db:
        assert db.execute("SELECT content FROM desk_memo").fetchone()[0] == data
        assert db.execute("SELECT make FROM garage_car").fetchone()[0] == "Тест"
    print("PASS migrations, rollback, restore with attachment")

"""Старый JSON, повтор миграции, восстановление в две независимые папки."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

sys.path[:0] = [str(Path("app").resolve()), str(Path.cwd())]
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    os.environ.update(PDC_DATA=temp, DJANGO_SETTINGS_MODULE="core.settings")
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from pdc import restore, snapshot
    from uuid import uuid4
    from drive.views import receive
    from bills.models import BalanceReading, Payment

    old = ("bills", "0001_initial")
    call_command("migrate", *old, verbosity=0)
    call_command("migrate", "drive", "0001_initial", verbosity=0)
    legacy = MigrationExecutor(connection).loader.project_state([old]).apps
    bill = legacy.get_model("bills", "Bill").objects.create(
        kind="loan", name="Пример", scope="me", balance=46000, months=12,
        rate=8, anchor=1, due="2026-02-01", revision=1)
    legacy.get_model("bills", "Payment").objects.create(
        day="2026-01-01", bill=bill, amount=5000, before={"revision": 0, "balance": "50000"},
        after={"revision": 1, "balance": "46000"})
    connection.close()
    source = root / "pdc.sqlite3"
    snapshot(source, root / "before.db")
    for _ in range(2):
        call_command("migrate", verbosity=0)
    payment = Payment.objects.get()
    assert payment.recorded_scope == "Раздел не подтверждён"
    assert not BalanceReading.objects.exists() and payment.receipt_id is None
    document = receive(uuid4(), "Чек.pdf", None, 4, 0, b"data")
    payment.receipt = document
    payment.save()
    BalanceReading.objects.create(bill=payment.bill, revision=2, day="2026-02-10",
                                  name="Пример", scope="me", balance=40000)
    connection.close()
    for folder in ("rollback", "recovered", "after"):
        (root / folder).mkdir()
    snapshot(source, root / "after/db")
    restore(root / "after/db", root / "recovered/db")
    restore(root / "before.db", root / "rollback/db")
    with closing(sqlite3.connect(root / "rollback/db")) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='bills_balancereading'").fetchone()
        assert db.execute("SELECT amount FROM bills_payment").fetchone() == (5000,)
    with closing(sqlite3.connect(root / "recovered/db")) as db:
        assert db.execute("SELECT balance FROM bills_balancereading").fetchone() == (40000,)
        assert db.execute("SELECT d.name FROM bills_payment p JOIN drive_document d "
                          "ON d.id=p.receipt_id").fetchone() == ("Чек.pdf",)
        assert (root / "recovered/objects" / document.blob.digest).read_bytes() == b"data"
    print("PASS bills migration, repeat, pre-migration rollback and new snapshot")

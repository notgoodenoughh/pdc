"""Проверка обновления и обратной миграции в изолированной временной БД."""
import os
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as temp:
    os.environ["PDC_DATA"] = temp
    os.environ["DJANGO_SETTINGS_MODULE"] = "core.settings"
    sys.path.insert(0, str(Path("app").resolve()))
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from core.models import Workspace
    from storage import snapshot

    if len(sys.argv) > 1:
        snapshot(Path(sys.argv[1]), Path(temp) / "pdc.sqlite3")
    else:
        call_command("migrate", "core", verbosity=0)
        Workspace.objects.create(pk=1, note="До подключения")
    before = list(Workspace.objects.values())
    assert "delivery_shift" not in connection.introspection.table_names()
    for target in [[], ["delivery", "zero"], []]:
        call_command("migrate", *target, verbosity=0)
        assert list(Workspace.objects.values()) == before
        assert ("delivery_shift" in connection.introspection.table_names()) == (not target)
    from delivery.models import Goal, CounterReading
    from datetime import date
    for app, old in [("bills", "0003"), ("delivery", "0004")]:
        call_command("migrate", app, old, verbosity=0)
    goal = Goal.objects.create(kind="offer", amount=100, first=date(2026, 12, 1),
                               last=date(2026, 12, 31), target=115, confirmed=17, checked=date(2026, 12, 2))
    for _ in range(2):
        call_command("migrate", verbosity=0)
        first = CounterReading.objects.get(goal=goal)
        assert first.total == 17 and first.delta is None and first.day == goal.checked
        assert "bills_paycheck" in connection.introspection.table_names()
        for app, old in [("delivery", "0004"), ("bills", "0003")]:
            call_command("migrate", app, old, verbosity=0)
        assert Goal.objects.get(pk=goal.pk).confirmed == 17
    connection.close()
    print("PASS delivery migration, reverse, reapply")

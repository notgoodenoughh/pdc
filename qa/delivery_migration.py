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
    connection.close()
    print("PASS delivery migration, reverse, reapply")

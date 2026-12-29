"""Расшифровки 2 голосов → черновик → SQLite, повтор и конкурентное подтверждение."""
import json
import os
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier

import django
from django.core.management import call_command
from django.db import connections

with tempfile.TemporaryDirectory(dir="private") as root:
    os.environ.update(DJANGO_SETTINGS_MODULE="core.settings",PDC_DATA=str(Path(root).resolve()))
    django.setup()
    from core.voice import draft,confirm
    from delivery.models import Shift
    call_command("migrate",verbosity=0)
    rows = json.loads(Path("private/recognition1.json").read_bytes())
    supported = {0,1,6,10,11,13,15,16,19}
    for i, row in enumerate(rows):
        before = Shift.objects.count()
        cmd = draft(row["text"],"pwa_voice",7,uuid.uuid4(),date(2026,12,29))
        assert Shift.objects.count()==before
        record = confirm(cmd,7)
        assert bool(record)==(i%20 in supported), (i,cmd["ambiguities"],cmd["missing_fields"])
        assert confirm(cmd,7)==record
    print("confirmed",Shift.objects.count(),"refused",len(rows)-Shift.objects.count())
    assert Shift.objects.count()==18
    barrier=Barrier(2)
    cmd = draft(rows[0]["text"],"pwa_voice",7,uuid.uuid4(),date(2026,12,29))

    def submit(_):
        try:
            barrier.wait(timeout=5)
            return confirm(cmd,7).pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert len(set(pool.map(submit,range(2))))==1
    assert Shift.objects.count()==19
    print("PASS concurrent confirmation")
    connections.close_all()

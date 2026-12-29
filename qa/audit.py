"""Временная синтетическая база. Время рендеринга без сети и браузера."""
import os
import sys
import tempfile
from pathlib import Path
from datetime import date, timedelta
from time import perf_counter
from statistics import median
from decimal import Decimal as D
from random import Random

sys.path.insert(0, str(Path("app").resolve()))
with tempfile.TemporaryDirectory() as folder:
    os.environ.update(PDC_DATA=folder, DJANGO_SETTINGS_MODULE="core.settings")
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from django.test import Client
    from django.contrib.auth.models import User
    from delivery.models import Shift
    from delivery.finance import calculate
    call_command("migrate", verbosity=0)

    rng = Random(42)
    rows = []
    for i in range(1000):
        gross = rng.randrange(100000, 500001)
        commission = rng.randrange(0, 40001)
        tax = ((gross - commission) * 8 + 50) // 100
        net = gross - commission - tax
        fee = (net * 175 + 5000) // 10000
        km = rng.randrange(0, 30001)
        fuel = (km * 1101 * 6237 + 500000) // 1000000
        wear = (km * 289 + 50) // 100
        s = Shift(day=date(2026,12,31)-timedelta(days=i), minutes=240, km=D(km)/100,
                  basis="gross", amount=D(gross)/100, service=D(commission)/100, park=D(0),
                  tax_rate=D(8), withdrawal_rate=D("1.75"), burn=D("11.01"), price=D("62.37"),
                  wear=D("2.89"), bonus=D(200), pending=D(500), extra=D("80.15"))
        r = calculate(s)
        assert r.profit*100 == net-fee-fuel-wear-8015
        assert r.cash*100 == gross-commission-fee-8015
        rows.append(s)
    Shift.objects.bulk_create(rows)
    client = Client(HTTP_HOST="127.0.0.1")
    client.force_login(User.objects.create_user("owner"))
    print("1000 integer controls OK")
    for route in ["/", "/delivery/?period=month&on=2026-12-01", "/delivery/?period=all", "/delivery/export/json/"]:
        samples = []
        for _ in range(5):
            start = perf_counter()
            response = client.get(route)
            samples.append(perf_counter() - start)
            assert response.status_code == 200
        print(route, round(median(samples)*1000), "ms", len(response.content), "bytes")
    connection.close()

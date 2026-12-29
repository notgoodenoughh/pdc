"""Наблюдения аудита на временной БД. Не фиксируем ошибки как ожидаемое поведение."""
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path("app").resolve()))
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(PDC_DATA=tmp, DJANGO_SETTINGS_MODULE="core.settings")
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from django.test import Client
    from django.test.utils import setup_test_environment
    from django.contrib.auth.models import User
    from core.dates import today
    from core.records import persist
    from delivery.views import historical
    from delivery.goal_views import GoalForm
    from delivery.models import Goal, Shift
    from delivery.month_end import month_end
    from bills.models import Bill
    from garage.stats import metrics
    from garage.models import Entry

    setup_test_environment()
    call_command("migrate", verbosity=0)
    c = Client(HTTP_HOST="127.0.0.1")
    c.force_login(User.objects.create_user("owner"))
    now = today()
    quick = dict(basis="net", day=now, amount=2350, price=60, burn=11, km=100,
                 start="18:00", end="22:00", zero_costs="on", revision=0, token=uuid4())
    print("quick", c.post("/delivery/new/", quick).status_code, "history", historical())
    future = quick | dict(day=now + timedelta(days=1), bonus=0, token=uuid4(), amount=5660)
    print("tomorrow", c.post("/delivery/new/", future).status_code, "history", historical())
    print("all", c.get("/delivery/?period=all").context["stats"]["sums"]["result"],
          "by today", month_end(now, [])["actual"])
    print("records", Shift.objects.count())
    forms = [GoalForm(dict(first=now, amount=a, revision=0, token=uuid4()),
                      instance=Goal(kind="month")) for a in (10000, 20000)]
    if all(f.is_valid() for f in forms):
        for f in forms:
            try:
                persist(f)
            except django.db.IntegrityError:
                print("constraint")
        print("active monthly goals", Goal.objects.filter(kind="month", archived=False).count(),
              "forecast target", month_end(now, [])["target"])

    bill = dict(name="Test", scope="me", due="2025-01-15", amount=1000, token=uuid4(), revision=0)
    assert c.post("/bills/new/subscription/", bill).status_code == 302
    b = Bill.objects.get()
    assert c.post(f"/bills/{b.pk}/pay/", dict(day="2025-01-15", amount=1000,
                  token=uuid4(), revision=0, loan_revision=0)).status_code == 302
    def totals():
        return [c.get("/bills/?month=2025-01&scope="+scope).context["paid_total"]
                for scope in ("me", "ip")]
    print("paid before me/IP", totals())
    print("scope edit", c.post(f"/bills/{b.pk}/edit/", bill | dict(scope="ip",
             due="2025-02-15", revision=1)).status_code, "paid after me/IP", totals())
    data = metrics(None, [Entry(kind="fuel", litres=20, odometer=100),
                          Entry(kind="fuel", litres=22, odometer=300)])
    print("fuel, cost per km, missing all payments", data["fuel"], data["cost"])
    assert Shift.objects.count() == 1 and historical() is None
    assert c.get("/delivery/?period=all").context["stats"]["sums"]["result"] == 1690
    assert month_end(now, [])["actual"] == 1690
    assert Goal.objects.filter(kind="month", archived=False).count() == 1
    assert totals() == [1000, 0]
    assert data["fuel"] is None and data["cost"] is None
    connection.close()

from datetime import date
from decimal import Decimal as D
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase
from .finance import calculate, forecast
from .models import Shift, Scenario
from .views import historical


class Audit(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.values = dict(day=date(2026, 12, 1), minutes=60, amount=1000, bonus=0,
                           withdrawal=0, extra=0, km=0, price=60, litres=2)

    def test_replay_after_archive(self):
        data = dict(token=uuid4(), revision=0, day="2026-12-01", basis="net", amount=500)
        self.assertEqual(self.client.post("/delivery/new/", data).status_code, 302)
        shift = Shift.objects.get()
        self.client.post(f"/delivery/archive/shift/{shift.pk}/", {"revision": 0})
        self.assertEqual(self.client.post("/delivery/new/", data).status_code, 409)
        self.assertTrue(Shift.objects.get().archived)

    def test_idle_fuel_history(self):
        Shift.objects.create(**self.values)
        self.assertEqual(calculate(Shift.objects.get()).result, 880)
        response = self.client.get("/delivery/plans/new/?history=1")
        self.assertRedirects(response, "/delivery/plans/")

    def test_single_rounding(self):
        Shift.objects.bulk_create([Shift(**(self.values | {"km": 10}), orders=i % 2) for i in range(101)])
        self.assertEqual(historical()["orders"], 0)

    def test_per_order_replaces_amount(self):
        data = dict(token=uuid4(), revision=0, name="А", basis="net", per_order=200,
                    orders=5, amount=0, bonus=300, include_bonus="on", km=0,
                    shifts=1, weeks=1, additional=0, zeros="on")
        self.assertEqual(self.client.post("/delivery/plans/new/", data).status_code, 302)
        self.assertEqual(forecast(Scenario.objects.get()).result, 1300)

    def test_large_valid_inputs(self):
        value = "9999999999.99"
        data = dict(token=uuid4(), revision=0, day="2026-12-01", amount=1000,
                    basis="net", km=value, burn=value, price=value, zeros="on")
        self.assertEqual(self.client.post("/delivery/new/", data).status_code, 302)
        row = calculate(Shift.objects.get())
        cents = (999999999999**3 + 500000) // 1000000
        self.assertEqual(row.fuel, D(f"{cents // 100}.{cents % 100:02d}"))
        self.assertEqual(self.client.get("/delivery/?period=all").status_code, 200)

    def test_litres_display(self):
        Shift.objects.create(**(self.values | {"litres":D("0.005")}))
        self.assertContains(self.client.get("/delivery/shift/1/"), "0,005 л")

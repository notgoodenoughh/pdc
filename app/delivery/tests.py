from datetime import date, time
from decimal import Decimal as D
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase, SimpleTestCase
from .finance import calculate, summarize, forecast
from .models import Shift, Scenario, Payment, Defaults


def sample(**changes):
    args = dict(day=date(2026, 12, 1), amount=D(2350), tax_rate=D(8), withdrawal=D(0),
                bonus=D(0), extra=D(90), km=D(100), burn=D(11), price=D(60),
                minutes=240, wear=D(3), orders=8)
    return Shift(**(args | changes))


class Arithmetic(SimpleTestCase):
    def test_controls(self):
        for item in [sample(basis="gross", amount=D(3200), bonus=D(200),
                            service=D(500), park=D(100), tax=D(250)),
                     sample(basis="net", tax=D(250), service=D(500), park=D(100))]:
            r = calculate(item)
            self.assertEqual((r.gross, r.net, r.fuel, r.result, r.profit, r.expenses),
                             (3200, 2350, 660, 1600, 1300, 1600))
            self.assertEqual((r.hourly, r.per_km, r.per_order, r.share), (400, 16, 200, 50))
        self.assertEqual(calculate(sample(km=D(120))).result, 1468)
        self.assertEqual(calculate(sample(km=D(1), burn=D(5), price=D("60.10"))).fuel, D("3.01"))

    def test_integer_reference(self):
        # Независимый расчёт в копейках, метрах и сотых литра/100 км.
        for metres, burn, price, net in [(1000, 500, 6010, 0), (99990, 1104, 6237, 234567),
                                          (1500, 763, 5509, 333), (0, 1200, 6050, 123)]:
            fuel = (metres * burn * price + 5000000) // 10000000
            fee = (net * 175 + 5000) // 10000
            wear = (metres * 289 + 500) // 1000
            row = calculate(sample(amount=D(net)/100, km=D(metres)/1000, burn=D(burn)/100,
                                   price=D(price)/100, wear=D("2.89"), withdrawal=None,
                                   withdrawal_rate=D("1.75"), extra=D(0)))
            self.assertEqual(row.profit * 100, net - fuel - fee - wear)

    def test_included(self):
        r = calculate(sample(bonus=D(300), pending=D(500), withdrawal=None, withdrawal_rate=D("1.5")))
        self.assertEqual((r.net, r.fee, r.result, r.without, r.impact),
                         (2350, D("35.25"), D("1564.75"), D("1269.25"), D("295.50")))
        self.assertIsNone(r.gross)
        self.assertEqual(calculate(sample(basis="day", amount=D(2500))).net, 2300)
        self.assertEqual(calculate(sample(litres=D(10))).fuel, 600)

    def test_missing(self):
        self.assertEqual(calculate(sample(amount=D(750))).result, 0)
        r = calculate(sample(km=D(0), amount=D(0), extra=D(50), minutes=0, orders=0))
        self.assertEqual((r.result, r.per_km, r.hourly, r.per_order), (-50, None, None, None))
        r = calculate(sample(price=None, start=time(22, 30), end=time(1), minutes=None))
        self.assertEqual((r.minutes, r.result, r.fuel), (150, None, None))
        self.assertIsNone(calculate(sample(basis="gross", service=None)).net)
        self.assertIsNone(calculate(sample(extra=None)).result)

    def test_weighted(self):
        rows = [calculate(sample()), calculate(sample(amount=D(1350), minutes=60)),
                calculate(sample(amount=None, minutes=300))]
        stats = summarize(rows, [])
        self.assertEqual((stats["hourly"], stats["average"], stats["done"]), (440, 1100, 2))
        self.assertEqual(stats["sums"]["result"], 2200)
        self.assertIsNone(stats["movement"])
        known = summarize(rows[:2], [Payment(amount=D(800)), Payment(amount=D(100))])
        self.assertEqual(known["movement"], 2620)
        self.assertEqual(known["impact"], 0)

    def test_plan(self):
        p = Scenario(basis="gross", commission_rate=D(10), tax_rate=D(8), orders=10,
                     per_order=D(200), bonus=D(500), km=D(0), withdrawal=D(0), extra=D(70),
                     weeks=4, shifts=3, goal=D(20000))
        r = forecast(p)
        self.assertEqual((r.result, r.sum_result, r.required), (2000, 24000, 10))
        p.include_bonus = False
        self.assertEqual(forecast(p).result, 1586)


class Web(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.entry = dict(day="2026-12-01", amount="2350", minutes=240, orders=8, zeros="on",
                          price="60,00", burn="11", km=100, tax_rate=8, basis="net",
                          token=str(uuid4()), revision=0, comment="=тест")

    def test_edit_snapshot(self):
        for _ in range(2):
            self.assertEqual(self.client.post("/delivery/new/", self.entry).status_code, 302)
        s = Shift.objects.get()
        self.assertEqual(calculate(s).result, 1690)
        defaults = Defaults.objects.get()
        self.client.post("/delivery/parameters/", dict(token=defaults.token, revision=0, price=81))
        self.assertEqual(Defaults.objects.get().price, 81)
        self.assertEqual(calculate(Shift.objects.get()).result, 1690)
        path = f"/delivery/shift/{s.pk}/edit/"
        self.assertEqual(self.client.post(path, self.entry | {"km": 120}).status_code, 302)
        self.assertEqual(self.client.post(path, self.entry).status_code, 409)
        self.assertEqual(calculate(Shift.objects.get()).result, 1558)
        for route in ["", "?period=all", "new/", "parameters/", "payment/", "plans/",
                      "plans/new/?history=1", f"shift/{s.pk}/", f"shift/{s.pk}/edit/"]:
            self.assertEqual(self.client.get("/delivery/" + route).status_code, 200, route)
        self.assertContains(self.client.get("/delivery/export/csv/"), "'=тест")
        data = self.client.get("/delivery/export/json/").json()
        self.assertEqual(D(data["shifts"][0]["calculated"]["result"]), 1558)
        self.assertNotIn("token", data["shifts"][0])

    def test_invalid_rate_and_payments(self):
        invalid = self.entry | {"withdrawal_rate": "101"}
        response = self.client.post("/delivery/new/", invalid)
        self.assertTrue(response.context["form"].has_error("withdrawal_rate"))
        self.assertFalse(Shift.objects.exists())
        self.client.post("/delivery/new/", self.entry)
        payment = {"kind": "repair", "amount": "200", "token": uuid4(), "revision": 0,
                   "day": self.entry["day"]}
        self.client.post("/delivery/payment/", payment)
        report = self.client.get("/delivery/?period=day&on=2026-12-01").context["stats"]
        self.assertEqual(report["movement"], 2150)
        self.assertEqual(report["sums"]["result"], 1690)
        self.assertEqual(self.client.get("/delivery/?period=day&on=2026-12-02").context["stats"]["n"], 0)

    def test_scenarios(self):
        self.client.post("/delivery/new/", self.entry)
        for number in [2, 4]:
            payload = self.entry | dict(name=f"План {number}", shifts=number, weeks=4, additional=0,
                                        token=str(uuid4()), include_bonus="on")
            self.assertEqual(self.client.post("/delivery/plans/new/", payload).status_code, 302)
        self.assertEqual(Shift.objects.count(), 1)
        self.assertEqual(Scenario.objects.count(), 2)
        response = self.client.get("/delivery/plans/")
        self.assertContains(response, "План 4")
        self.assertContains(response, "План 2")
        self.assertEqual({forecast(p).sum_result for p in Scenario.objects.all()}, {13520, 27040})

    def test_draft_and_archive(self):
        payload = dict(day="2026-12-02", basis="net", token=str(uuid4()), revision=0)
        self.assertEqual(self.client.post("/delivery/new/", payload).status_code, 302)
        s = Shift.objects.get()
        self.assertIsNone(calculate(s).result)
        self.assertEqual(self.client.post(f"/delivery/archive/shift/{s.pk}/", {"revision": 0}).status_code, 302)
        self.assertNotContains(self.client.get("/delivery/?period=all"), "Черновик")
        self.assertContains(self.client.get("/delivery/?archive=1"), "Черновик")
        self.client.logout()
        for route in ["", "export/json/", "export/csv/", "plans/", "new/"]:
            self.assertEqual(self.client.get("/delivery/" + route).status_code, 302)

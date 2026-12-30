from datetime import date
from decimal import Decimal as D
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from delivery.models import Schedule, Shift, Payment as TripPayment
from .models import Paycheck, Bill, Payment
from .monthly import overview
from delivery.outlook import planning


class MonthlyTests(TestCase):
    start = date(2027, 1, 1)
    day = date(2027, 1, 15)

    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))

    def test_scopes_and_payments(self):
        for kind, amount in (("advance", 100), ("salary", 200)):
            Paycheck.objects.create(day=self.day, kind=kind, amount=amount)
        bill = Bill.objects.create(name="Связь", kind="subscription", amount=40, scope="ip",
                                   due=date(2027, 2, 1), anchor=1)
        for scope, amount in (("me", 10), ("ip", 20), ("", 5)):
            Payment.objects.create(day=self.day, amount=amount, before={"scope": scope},
                                   after={}, bill=bill)
        Payment.objects.create(day=self.day, amount=99, before={}, after={}, bill=bill,
                               reversed_at=timezone.now())
        Shift.objects.create(day=self.day, amount=2400, km=100, burn=11, price=62, tax=80,
                             withdrawal=10, extra=8, pending=200, bonus=100, minutes=240)
        TripPayment.objects.create(day=self.day, amount=700, kind="fuel")
        Shift.objects.create(day=self.start)
        facts = overview(self.start, self.day, "")
        self.assertEqual(facts["current"]["delivery"], 1700)
        self.assertEqual(facts["current"]["incomplete"], 1)
        self.assertEqual(facts["current"]["unknown"], 5)
        self.assertEqual(facts["current"]["subscriptions"], 35)
        self.assertEqual(facts["after"], 1965)
        self.assertEqual(overview(self.start, self.day, "ip")["after"], -20)
        self.assertEqual(overview(self.start, self.day, "me")["after"], 290)
        self.assertEqual(planning(self.start, self.day, set())["hourly"], 400)

    def test_early_payment_and_remaining_schedule(self):
        bill = Bill.objects.create(kind="loan", due=self.day, anchor=15, balance=1000, rate=0, months=2)
        Payment.objects.create(day=self.start, bill=bill, amount=100, early=True, before={"scope":"me"}, after={})
        Paycheck.objects.create(day=self.day, kind="salary", amount=1500)
        facts = overview(self.start, self.day, "")
        self.assertEqual((facts["after"], facts["loan_total"], facts["load"]), (900, 600, 40))

    def test_boundaries(self):
        dec = date(2026, 12, 31)
        Paycheck.objects.create(day=dec, kind="advance", amount=30)
        Paycheck.objects.create(day=self.day, kind="salary", amount=20, archived=True)
        Paycheck.objects.create(day=date(2027, 1, 16), kind="salary", amount=10)
        Bill.objects.create(kind="once", due=self.day, anchor=15, amount="100.01")
        facts = overview(self.start, self.day, "")
        self.assertIsNone(facts["current"]["result"])
        self.assertEqual(facts["after"], D("-100.01"))
        self.assertEqual(facts["previous"]["result"], 30)
        self.assertIsNone(overview(dec.replace(day=1), self.day, "")["after"])

    def test_schedule_and_weighted_pace(self):
        Schedule.objects.create(month=self.start, days=["2027-01-15", "2027-01-16"])
        for day, amount, minutes in ((self.day,100,60),(self.day,200,60),(self.start,500,180)):
            Shift.objects.create(day=day, amount=amount, minutes=minutes, bonus=0,
                                 withdrawal=0, extra=0, km=100, burn=10, price=10)
        p = planning(self.start, self.day, {self.day})
        self.assertEqual(p["days"][0], (date(2027, 1, 16), True))
        self.assertEqual((p["count"], p["average"], p["hourly"]), (2, 250, 100))

    @patch("bills.views.today", return_value=day)
    def test_page(self, _):
        url = "/bills/month/"
        self.assertContains(self.client.get(url+"?month=x"), 'id="monthPlan"')
        for query in ("scope=me", "scope=ip", "month=2026-12"):
            self.assertNotContains(self.client.get(url+"?"+query), 'id="monthPlan"')
        self.assertEqual(self.client.post(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

from datetime import date
from uuid import uuid4
from decimal import Decimal as D
from django.contrib.auth.models import User
from django.test import TestCase
from .models import Car, Entry
from .stats import metrics
from .views import alerts
from delivery.models import Payment


class GarageTests(TestCase):
    def test_car(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.client.get("/garage/profile/")
        car = Car.objects.get()
        form = dict(make="Пример", odometer=120000, token=car.token, revision=0)
        self.assertEqual(self.client.post("/garage/profile/", form).status_code, 302)
        self.assertEqual(self.client.post("/garage/profile/", form).status_code, 409)
        self.assertContains(self.client.get("/garage/"), "Пример")
        self.client.post("/garage/new/", dict(day="2026-01-01", kind="oil", paid=3000,
                                              next_km=120100, token=uuid4(), revision=0))
        self.assertFalse(alerts(date(2026, 1, 2)).exists())
        Entry.objects.create(day=date(2026, 1, 2), kind="meter", odometer=120100)
        self.assertTrue(alerts(date(2026, 1, 2)).exists())
        self.assertFalse(Payment.objects.exists())

    def test_partial_refills(self):
        rows = [Entry(kind="fuel", full=True, odometer=1000, litres=D(25), paid=D(1500)),
                Entry(kind="fuel", litres=D(8), paid=D(480)),
                Entry(kind="fuel", full=True, odometer=1200, litres=D(14), paid=D(840))]
        self.assertEqual(metrics(None, rows)["burn"], 11)
        rows[1].litres = None
        self.assertIsNone(metrics(None, rows)["burn"])
        rows[2].odometer = 999
        self.assertTrue(metrics(None, rows)["inconsistent"])
        self.assertIsNone(metrics(None, rows)["cost"])

    def test_split(self):
        rows = [Entry(odometer=1100, work_km=60), Entry(odometer=1130)]
        result = metrics(Car(odometer=1000), rows)
        self.assertEqual((result["personal"],result["work"],result["unknown"]),(40,60,30))

    def test_unknown_zero_and_mixed_payments(self):
        rows = [Entry(kind="fuel", odometer=i) for i in (100, 300)]
        self.assertIsNone(metrics(None, rows)["fuel"])
        rows[0].paid = D(0)
        self.assertEqual(metrics(None, rows)["paid"], 0)
        self.assertEqual(metrics(None, rows)["missing_paid"], 1)
        self.assertIsNone(metrics(None, rows)["cost"])
        rows[1].paid = D(0)
        self.assertEqual(metrics(None, rows)["cost"], 0)

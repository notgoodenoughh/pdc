from datetime import date
from decimal import Decimal as D
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from .finance import forecast
from .models import Goal, Schedule, Shift, Scenario
from .month_end import month_end, projection


class MonthEndTests(TestCase):
    def test_goal_pace(self):
        plan = projection(D("12000"), D("20000"), D("2000"), 240, 4)
        self.assertEqual((plan["end"], plan["duration"], plan["needed"]), (20000, 960, 4))
        self.assertEqual(projection(100, 100, -1, 120, 0)["duration"], 0)
        self.assertIsNone(projection(10, 20, 0, 60, 2)["duration"])
        self.assertIsNone(projection(10, 20, -1, 60, 2)["needed"])
        self.assertEqual(projection(D(0), D(1), D(3), 61, 1)["duration"], 21)

    def test_compare(self):
        now = date(2026, 12, 28)
        start = now.replace(day=1)
        Goal.objects.create(kind="month", first=start, last=now.replace(day=31), amount=20000)
        Goal.objects.create(kind="offer", first=start, last=now.replace(day=31), amount=14000, target=115)
        Schedule.objects.create(month=start, days=["2026-12-28", "2026-12-29", "2026-12-31"])
        item = dict(minutes=240, km=0, extra=0, withdrawal=0, bonus=500, pending=2000)
        Shift.objects.create(day=now, amount=12000, **item)
        scenario = Scenario.objects.create(name="Вечер", amount=2500, shifts=5, **item)
        result = month_end(now, [forecast(scenario)])
        a, b = result["variants"]
        self.assertEqual((a["n"], b["n"]), (3, 2))
        self.assertEqual((a["base"]["end"], b["plain"]["end"]), (19500, 16000))
        self.assertEqual(a["base"]["needed"], 4)
        self.client.force_login(User.objects.create_user("owner"))
        with patch("delivery.views.today", return_value=now):
            self.assertContains(self.client.get("/delivery/plans/"), "До конца месяца")
        self.assertEqual(Shift.objects.count(), 1)
        Shift.objects.create(day=start, amount=500)
        self.assertIsNone(month_end(now, [forecast(scenario)])["actual"])

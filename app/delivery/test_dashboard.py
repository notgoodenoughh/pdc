from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
import json
import tempfile
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from core.backup_status import backup_status
from core.models import Workspace
from .models import Shift, Scenario, Payment


class Dashboard(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.now = datetime(2026, 12, 31, 22, tzinfo=timezone.utc)
        self.day = date(2027, 1, 1)
        self.values = dict(amount=800, extra=100, minutes=60, km=0, withdrawal=0, bonus=0)

    def home(self):
        from django.utils import timezone as tz
        with patch("core.views.timezone", wraps=tz) as clock:
            clock.now.return_value = self.now
            return self.client.get("/")

    def test_calendar_and_last(self):
        old = Shift.objects.create(day=date(2026, 12, 31), **self.values)
        Shift.objects.create(day=self.day, archived=True, **self.values)
        Shift.objects.create(day=date(2027, 1, 2), **self.values)
        page = self.home()
        self.assertContains(page, "пока нет смен")
        self.assertContains(page, f'/delivery/shift/{old.pk}/')
        self.assertContains(page, 'from=2027-01-01&amp;to=2027-01-01')
        Workspace.objects.update(zone="UTC")
        self.assertContains(self.home(), "700 ₽")

    def test_week_across_new_year_and_cumulative_loss(self):
        from .templatetags.delivery_ui import dashboard
        Shift.objects.create(day=date(2026, 12, 31), **self.values)
        Shift.objects.create(day=self.day, **(self.values | {"amount": 0}))
        Shift.objects.create(day=self.day, amount=999)
        Shift.objects.create(day=self.day, archived=True, **self.values)
        data = dashboard(self.day)
        self.assertEqual(data["month"]["s"]["sums"]["result"], -100)
        self.assertEqual(data["week"]["s"]["sums"]["result"], 600)
        self.assertGreater(data["month"]["end"], data["month"]["zero"])
        self.assertLess(data["week"]["end"], data["week"]["zero"])
        self.assertEqual(data["week"]["s"]["done"], 2)

    def test_dashboard_shares_history_with_goals(self):
        from .models import Goal
        from .progress import cards
        from .templatetags.delivery_ui import dashboard
        earlier = self.day - timedelta(days=100)
        goal = Goal.objects.create(kind="month", first=earlier, last=self.day, amount=5000)
        Shift.objects.create(day=earlier, **self.values)
        Shift.objects.create(day=self.day, **self.values)
        Shift.objects.create(day=self.day, archived=True, **self.values)
        with self.assertNumQueries(3):  # Цели, смены, график
            data = dashboard(self.day)
        self.assertEqual(data["cards"], cards([goal], self.day))
        self.assertEqual(data["cards"][0]["done"], 1400)
        self.assertEqual(data["month"]["s"]["sums"]["result"], 700)

    def test_one_cohort(self):
        Shift.objects.create(day=self.day, **self.values)
        Shift.objects.create(day=self.day, **(self.values | {"amount": 0, "minutes": 180}))
        draft = Shift.objects.create(day=self.day, amount=9999)
        Payment.objects.create(day=self.day, amount=9000, kind="fuel")
        Scenario.objects.create(name="не факт", amount=8888)
        page = self.home()
        for value in ("600 ₽", "800 ₽", "200 ₽", "150 ₽", "Учтено смен 2 из 3",
                      "Черновик", f"/delivery/shift/{draft.pk}/edit/"):
            self.assertContains(page, value)

    def test_status(self):
        with tempfile.TemporaryDirectory() as folder, self.settings(VAULT_STATE=Path(folder)):
            path = Path(folder) / "success.json"
            for value in (None, "{}", "{", "null"):
                if value:
                    path.write_text(value)
                self.assertContains(self.home(), "Автокопия не подтверждена")
            def status(age):
                stamp = (self.now - age).strftime("%Y%m%dT%H%M%SZ")
                path.write_text(json.dumps(dict(name=stamp+"-"+"a"*64+".age",
                                                sha256="d"*64, link="hidden")))
                return backup_status(self.now, "Europe/Moscow")
            self.assertTrue(status(timedelta(seconds=-1))["warning"])
            self.assertFalse(status(timedelta(hours=12, minutes=59))["warning"])
            self.assertContains(self.home(), "31.12.2026 в 12:01")
            (Path(folder) / "last-error").touch()
            self.assertContains(self.home(), "Ошибка отправки")
            status(timedelta(hours=13))
            self.assertContains(self.home(), "Автокопия просрочена")
            self.assertNotContains(self.client.get("/data/"), "dddddddddddd")
            self.client.logout()
            self.assertEqual(self.home().status_code, 302)

    def test_comparison(self):
        fields = dict(km=D(0), bonus=D(0), extra=D(0), withdrawal=D(0))
        base = Scenario.objects.create(name="А", amount=100, **fields)
        Scenario.objects.create(name="Б", amount=150, shifts=2, **fields)
        Scenario.objects.create(name="Черновик", **fields)
        result = self.client.get(f"/delivery/plans/?base={base.pk}")
        self.assertContains(result, '200 ₽')
        self.assertIn(D(200), [row.delta for row in result.context["rows"]])
        self.assertFalse(Shift.objects.exists())


    def test_day_actions(self):
        from bills.models import Bill
        from .models import Goal, Schedule
        bill = Bill.objects.create(kind="loan", name="Кредит", balance=10000, rate=0, months=4,
                                  due=self.day, anchor=1)
        goal = Goal.objects.create(kind="month", first=self.day, last=self.day.replace(day=31), amount=8400)
        self.assertContains(self.home(), "#calendar")
        Schedule.objects.create(month=self.day, days=[self.day.replace(day=d).isoformat() for d in range(2,6)])
        page = self.home()
        for value in (f"/bills/{bill.pk}/", "2 500 ₽", "2 100 ₽", "8 400 ₽", f"#goal-{goal.pk}"):
            self.assertContains(page, value)
        draft = Shift.objects.create(day=self.day)
        Shift.objects.create(day=self.day, **self.values)
        self.assertContains(self.home(), f"/delivery/shift/{draft.pk}/edit/")

    def test_equal_adjacent_intervals_weighted_and_partial(self):
        for day, amount, minutes in [(29, 600, 60), (31, 1000, 180)]:
            Shift.objects.create(day=date(2026, 12, day),
                                 **(self.values | dict(amount=amount, minutes=minutes)))
        Shift.objects.create(day=self.day, **self.values)
        Shift.objects.create(day=date(2027, 1, 4), **self.values)
        with patch("delivery.views.today", return_value=date(2027, 1, 3)):
            page = self.client.get("/delivery/?period=month&on=2027-01-03")
            self.assertContains(page, "Неполный месяц")
            old = page.context["previous"]
            self.assertEqual((old["first"], old["last"]), (date(2026, 12, 29), date(2026, 12, 31)))
            self.assertEqual(old["stats"]["hourly"], 350)
            self.assertEqual(page.context["stats"]["sums"]["result"], 700)
            self.assertIsNone(self.client.get("/delivery/?period=all").context["previous"])

from datetime import date, timedelta
from decimal import Decimal as D
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase

from .finance import calculate, forecast
from .insights import breakdown, thresholds
from .models import Goal, Scenario, Schedule, Shift
from .periods import today, bounds
from .progress import progress, cards


class Targets(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.day = date(2026, 12, 24)
        self.days = [self.day + timedelta(days=i) for i in range(1, 5)]
        self.offer = Goal(kind="offer", first=self.day, last=self.days[-1], amount=14000, target=115)
        self.cash = Goal(kind="week", first=self.day, last=self.days[-1], amount=D("20000"))

    def shift(self, amount=12000, handoffs=68, minutes=240, **kwargs):
        return calculate(Shift(day=kwargs.pop("day", self.day), orders=10, handoffs=handoffs,
                               amount=amount, minutes=minutes, km=0, extra=0, withdrawal=0, **kwargs))

    def test_attendance_follows_active_dates(self):
        from unittest.mock import patch
        month = self.day.replace(day=1)
        plan = Schedule.objects.create(month=month, days=["2026-12-23", "2026-12-24", "2026-12-25"])
        Shift.objects.create(day=self.day)
        Shift.objects.create(day=self.day)
        other = Shift.objects.create(day=month)
        Shift.objects.create(day=date(2026,12,23), archived=True)
        Shift.objects.create(day=date(2027,1,1))
        url = "/delivery/goals/?month=2026-12-01"
        with patch("delivery.goal_views.today", return_value=self.day):
            response = self.client.get(url)
            self.assertEqual(response.context["recorded"], {"2026-12-01", "2026-12-24"})
            self.assertContains(response, 'class="worked"', count=2)
            self.assertContains(response, 'class="past"', count=22)
            other.archived = True
            other.save()
            self.assertContains(self.client.get(url), 'class="worked"', count=1)
        self.assertEqual(Schedule.objects.get().days, plan.days)

    def test_target_counts_and_check(self):
        rows = [self.shift()]
        first = progress(self.offer, rows, self.days, self.day)
        self.assertEqual((first["done"], first["left"], first["per"]), (68, 47, 12))
        self.assertEqual([x for _, x in first["allocation"]], [12, 12, 12, 11])
        rows.append(self.shift(day=self.days[0], handoffs=15, amount=3200))
        current = progress(self.offer, rows, self.days, self.days[0])
        self.assertEqual((current["left"], current["per"]), (32, 11))
        self.offer.checked, self.offer.confirmed = self.day, 62
        rows[0] = self.shift(handoffs=99)
        self.assertEqual(progress(self.offer, rows, self.days, self.days[0])["done"], 62)
        self.assertEqual(progress(self.cash, rows, self.days, self.days[0])["done"], 15200)

    def test_payment_never_added_twice(self):
        row = self.shift(15500, 115, bonus=14000)
        self.assertEqual(progress(self.offer, [row], self.days, self.day)["left"], 0)
        data = progress(self.cash, [row], self.days, self.day)
        self.assertEqual(data["done"], 15500)
        self.assertEqual(data["projection"], 15500 + 4 * 1500)

    def test_legacy_and_late(self):
        row = self.shift(handoffs=None)
        stats = progress(self.offer, [row], self.days, self.day)
        self.assertEqual((stats["missing"], stats["done"], stats["rate"]), (1, 0, None))
        row.item.handoffs = 0
        self.assertEqual(row.item.goal_count, 0)
        row.item.handoffs = row.item.orders = None
        stats = progress(self.offer, [row], [], self.day)
        self.assertEqual((stats["missing"], stats["done"], stats["per"]), (1, 0, None))
        self.assertTrue(progress(self.offer, [], self.days, date(2027, 1, 1))["expired"])
        self.assertIsNone(progress(self.offer, [self.shift(handoffs=0)], self.days, self.day)["duration"])

    def test_replan(self):
        rows = [self.shift()]
        self.assertEqual(progress(self.cash, rows, self.days, self.day)["per"], 2000)
        rows.append(self.shift(day=self.days[0], amount=3200))
        self.assertEqual(progress(self.cash, rows, self.days, self.days[0])["per"], 1600)
        self.assertEqual(progress(self.cash, rows, self.days, self.days[2])["per"], 2400)
        self.assertEqual(progress(self.cash, [self.shift(-1, minutes=None)], self.days,
                                  self.days[1])["per"], D("6667.00"))
        self.assertEqual(progress(self.cash, [self.shift(10000)], self.days,
                                  self.days[1])["per"], D("3333.34"))

    def test_weighted(self):
        group = breakdown([self.shift(600, minutes=60), self.shift(1200, minutes=180),
                           self.shift(900, minutes=0)], self.day)["current"]
        self.assertEqual((group["hourly"], group["count"], group["n"]), (450, 3, 2))

    def test_threshold(self):
        plan = Scenario(km=100, burn=11, price=60, wear=3, extra=40, withdrawal=0,
                        minutes=240, desired=400, amount=0, bonus=0)
        self.assertEqual(thresholds(forecast(plan)), dict(base=700, wear=1000, target=2300, full=2600))
        plan.withdrawal, plan.withdrawal_rate = None, D("2.50")
        limit = thresholds(forecast(plan))["full"]
        for amount, enough in ((limit, True), (limit - D(".01"), False)):
            plan.amount = amount
            self.assertEqual(forecast(plan).profit >= 1600, enough)
        plan.withdrawal_rate = 100
        self.assertIsNone(thresholds(forecast(plan))["base"])

    def test_shift_sync_edit_and_archive(self):
        day = today()
        Goal.objects.create(kind="offer", first=day, last=day, amount=14000, target=115)
        data = dict(token=str(uuid4()), revision=0, day=day, orders=10, handoffs=15,
                    basis="net", amount=1700, capture_type="shift")
        for _ in range(2):
            self.assertEqual(self.client.post("/sync/", data).status_code, 200)
        shift = Shift.objects.get()
        self.assertContains(self.client.get("/delivery/goals/"), "15 из 115")
        data["handoffs"] = 20
        self.assertEqual(self.client.post(f"/delivery/shift/{shift.pk}/edit/", data).status_code, 302)
        self.assertContains(self.client.get("/delivery/goals/"), "20 из 115")
        self.assertEqual(Shift.objects.get().orders, 10)
        Shift.objects.update(archived=True)
        self.assertContains(self.client.get("/delivery/goals/"), "— из 115")

    def test_daily_counter(self):
        now = today()
        Goal.objects.create(kind="offer", first=now, last=now, target=115, amount=14000)
        self.assertNotContains(self.client.get("/delivery/new/"), 'name="handoffs"')
        self.assertNotContains(self.client.get("/capture/"), 'name="handoffs"')
        shift = Shift.objects.create(day=now, orders=18)
        self.assertNotContains(self.client.get("/delivery/goals/"), "18 из 115")
        self.assertIsNone(shift.goal_count)
        self.assertIsNone(shift.handoffs)
        shift.handoffs = 22
        shift.save()
        self.assertContains(self.client.get("/delivery/goals/"), "22 из 115")
        self.assertContains(self.client.get(f"/delivery/shift/{shift.pk}/edit/"), 'name="handoffs"')

    def test_form_roundtrip(self):
        now = today()
        data = dict(token=str(uuid4()), revision=0, amount="14000", first=now, last=now,
                    checked=now, confirmed=68, target=115)
        url = "/delivery/goals/new/offer/"
        for _ in range(2):
            self.assertEqual(self.client.post(url, data).status_code, 302)
        goal = Goal.objects.get()
        edit = f"/delivery/goals/edit/{goal.pk}/"
        self.assertEqual(self.client.post(edit, dict(data, confirmed=70)).status_code, 302)
        self.assertEqual(self.client.post(edit, data).status_code, 409)
        self.assertContains(self.client.get("/delivery/goals/"), "70 из 115")
        self.assertEqual(self.client.get("/delivery/export/json/").json()["goals"][0]["confirmed"], 70)
        for changes in (dict(target=0), dict(confirmed=""), dict(amount=0), dict(last=now-timedelta(days=1))):
            self.assertTrue(self.client.post(url, dict(data, **changes)).context["form"].errors)
        self.client.logout()
        self.assertEqual(self.client.get("/delivery/goals/").status_code, 302)

    def test_money_period_and_schedule(self):
        now = today()
        for kind in ("week", "month"):
            data = dict(token=str(uuid4()), revision=0, amount="15000,55", first=now)
            self.assertEqual(self.client.post(f"/delivery/goals/new/{kind}/", data).status_code, 302)
            obj = Goal.objects.get(kind=kind)
            self.assertEqual((obj.first, obj.last), bounds({"period": kind}))
        data = dict(token=str(uuid4()), revision=0, days=[now.isoformat()] * 2)
        url = "/delivery/goals/"
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(Schedule.objects.get().days, [now.isoformat()])
        self.assertEqual([c["per"] for c in cards(list(Goal.objects.all()), now)], [D("15000.55")]*2)
        self.assertContains(self.client.get("/"), "за выход")
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(self.client.post(url, dict(data, revision=1, days=[])).status_code, 302)
        self.assertEqual(Schedule.objects.get().days, [])
        self.assertEqual(self.client.post(url, data).status_code, 409)

    def test_running_total_ignores_orders_and_retries(self):
        from unittest.mock import patch
        now = today()
        yesterday = now - timedelta(days=1)
        offer = Goal.objects.create(kind="offer", first=yesterday, last=now+timedelta(days=4),
                                    amount=14000, target=115)
        url = "/delivery/goals/"
        data = dict(counter=offer.pk, revision=0, confirmed=17)
        Shift.objects.create(day=yesterday, orders=18, minutes=240, amount=1500)
        with patch("delivery.goal_views.today", return_value=yesterday):
            self.assertEqual(self.client.post(url, data).status_code, 302)
        Shift.objects.create(day=now, orders=32, handoffs=10, minutes=120, amount=1200)
        self.assertContains(self.client.get(url), "17 из 115")
        data.update(revision=1, confirmed=27)
        for _ in range(2):
            self.assertEqual(self.client.post(url, data).status_code, 302)
        offer.refresh_from_db()
        self.assertEqual((offer.confirmed, offer.checked, offer.revision), (27, now, 2))
        self.assertEqual(self.client.post(url, dict(data, confirmed=12)).status_code, 409)
        self.assertContains(self.client.get(url), "27 из 115")
        stats = progress(offer, [self.shift(day=yesterday, handoffs=7), self.shift(day=now, handoffs=10)],
                         [now+timedelta(days=i) for i in range(1,5)], now)
        self.assertEqual((stats["done"], stats["left"], stats["per"]), (27, 88, 22))
        self.assertEqual(stats["projection"], 81)
        self.assertEqual(Shift.objects.count(), 2)
        self.assertEqual(Shift.objects.get(day=now).orders, 32)
        self.assertEqual(self.client.get("/delivery/export/json/").json()["goals"][0]["confirmed"], 27)
        self.assertEqual(self.client.post(url, dict(data, revision=2, confirmed=0)).status_code, 302)
        self.assertContains(self.client.get(url), "0 из 115")
        self.assertEqual(list(offer.readings.values_list("delta", flat=True)), [-27, 10, None])
        self.assertEqual(self.client.get("/delivery/export/json/").json()["counter_readings"][1]["delta"], 10)

    def test_counter_constraints(self):
        now = today()
        g = Goal.objects.create(kind="offer", first=now, last=now, amount=9000, target=50)
        path = "/delivery/goals/"
        data = dict(counter=g.pk, revision=0, confirmed=34)
        for value in ("", "-1", "3.2", "999999999999999999"):
            self.assertEqual(self.client.post(path, dict(data, confirmed=value)).status_code, 422)
        self.assertIsNone(Goal.objects.get().confirmed)
        for change in (dict(archived=True), dict(archived=False, kind="month"),
                       dict(kind="offer", first=now+timedelta(days=1), last=now+timedelta(days=2))):
            Goal.objects.update(**change)
            self.assertEqual(self.client.post(path, data).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.post(path, data).status_code, 302)

    def test_optional_initial_counter_and_other_offers(self):
        day = today()
        data = dict(token=uuid4(), revision=0, amount=14000, first=day, last=day,
                    confirmed=17, target=115)
        self.assertEqual(self.client.post("/delivery/goals/new/offer/", data).status_code, 302)
        first = Goal.objects.get()
        self.assertEqual(first.checked, day)
        another = Goal.objects.create(kind="offer", first=day, last=day, amount=2000, target=40)
        url = "/delivery/goals/"
        self.assertEqual(self.client.post(url, dict(counter=first.pk, revision=0, confirmed=120)).status_code, 302)
        page = self.client.get(url)
        self.assertContains(page, "Порог достигнут")
        self.assertContains(page, "120 из 115")
        self.assertContains(page, "— из 40")
        another.refresh_from_db()
        self.assertIsNone(another.confirmed)
        self.assertFalse(Shift.objects.exists())

    def test_december_and_january_days_inclusive(self):
        day = date(2026, 12, 29)
        dates = [day + timedelta(days=n) for n in range(4)]
        goal = Goal.objects.create(kind="offer", first=day-timedelta(days=1), last=dates[-1],
                                   target=115, amount=14000, checked=day, confirmed=27)
        dec = "/delivery/goals/?month=2026-12-01"
        jan = "/delivery/goals/?month=2027-01-01"
        response = self.client.post(dec, dict(token=uuid4(), revision=0, days=dates[:3], browse="2027-01-01"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Schedule.objects.exists())
        response = self.client.post(jan, dict(token=uuid4(), revision=0, days=[dates[-1]],
                                              pending=response.context["pending"], browse="2026-12-01"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].cleaned_data["days"], [str(d) for d in dates[:3]])
        data = dict(token=response.context["form"]["token"].value(), revision=0, days=dates[:3],
                    pending=response.context["pending"])
        self.assertEqual(self.client.post(dec, data).status_code, 302)
        self.assertEqual(Schedule.objects.count(), 2)
        stats = cards([goal], day)[0]
        self.assertEqual(stats["dates"], dates)
        self.assertEqual(stats["per"], 22)
        Shift.objects.create(day=day, amount=1200)
        self.assertEqual(cards([goal], day)[0]["dates"], dates[1:])
        self.assertEqual(cards([goal], dates[-1])[0]["dates"], dates[-1:])

    def test_today_is_not_closed_by_total(self):
        self.offer.checked = self.day
        self.offer.confirmed = 17
        self.assertEqual(progress(self.offer, [], [self.day], self.day)["dates"], [self.day])
        self.assertEqual(progress(self.offer, [self.shift()], [self.day], self.day)["dates"], [])

    def test_concurrent_calendar_changes_do_not_partly_save(self):
        import json
        jan = Schedule.objects.create(month=date(2027,1,1), days=["2027-01-02"], revision=2)
        payload = {"2027-01-01":dict(token=str(jan.token), revision=1, days=["2027-01-01"])}
        url = "/delivery/goals/?month=2026-12-01"
        data = dict(token=uuid4(), revision=0, days=["2026-12-30"], pending=json.dumps(payload))
        self.assertEqual(self.client.post(url, data).status_code, 409)
        self.assertEqual(Schedule.objects.count(), 1)
        self.assertEqual(Schedule.objects.get().days, ["2027-01-02"])
        payload["2027-01-01"].update(revision=2, days=["2026-12-31"])
        self.assertEqual(self.client.post(url, dict(data,pending=json.dumps(payload))).status_code, 422)
        self.assertEqual(Schedule.objects.count(), 1)
        payload["2027-01-01"]["days"] = []
        self.assertEqual(self.client.post(url, dict(data,pending=json.dumps(payload))).status_code, 302)
        jan.refresh_from_db()
        self.assertEqual(jan.days, [])

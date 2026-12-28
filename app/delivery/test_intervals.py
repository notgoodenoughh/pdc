from datetime import date
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase

from .finance import calculate, summarize
from .models import Shift


class ShiftIntervals(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.data = dict(token=str(uuid4()), revision=0, day="2026-12-24", amount="2350",
                         basis="net", zero_costs="on", km="100", burn="11", price="60",
                         start="09:00", end="11:30", start_1="18:00", end_1="19:30")

    def test_preview_save_edit_export(self):
        preview = self.client.post("/delivery/preview/", self.data).json()
        self.assertEqual(preview["hourly"], "422,50")
        self.assertFalse(Shift.objects.exists())
        for _ in range(2):
            response = self.client.post("/delivery/new/", dict(self.data, next_day=1, week=1))
            self.assertEqual(response.url, "/delivery/new/?on=2026-12-25&week=1")
        item = Shift.objects.get()
        self.assertIsNone(item.bonus)
        self.assertEqual(calculate(item).result, 1690)
        self.assertEqual(calculate(item).minutes, 240)
        self.assertContains(self.client.get("/delivery/export/csv/"), "09:00–11:30 · 18:00–19:30")
        exported = self.client.get("/delivery/export/json/").json()["shifts"][0]
        self.assertEqual(exported["extra_times"], [["18:00", "19:30"]])
        self.assertEqual(exported["calculated"]["minutes"], 240)
        other = self.client.post("/delivery/preview/", dict(self.data, token=str(uuid4()))).json()
        self.assertEqual(other["count"], 1)
        self.assertEqual(other["days"][self.data["day"]][0]["time"], item.interval_text)
        edit = f"/delivery/shift/{item.pk}/edit/"
        self.assertContains(self.client.get(edit), "18:00")
        self.client.post(edit, dict(self.data, end_1="20:00"))
        item.refresh_from_db()
        self.assertEqual(calculate(item).minutes, 270)
        self.assertEqual(self.client.post(edit, self.data).status_code, 409)
        self.client.post(edit, dict(self.data, revision=1, start_1="", end_1=""))
        item.refresh_from_db()
        self.assertEqual(calculate(item).minutes, 150)
        self.assertEqual(item.extra_times, [])

    def test_overnight_and_sync(self):
        entry = dict(self.data, start="22:00", end="00:30", start_1="01:00",
                     end_1="02:00", capture_type="shift")
        for _ in range(2):
            self.assertEqual(self.client.post("/sync/", entry).status_code, 200)
        row = calculate(Shift.objects.get())
        self.assertEqual(row.minutes, 210)
        self.assertEqual(summarize([row], [])["sums"]["minutes"], 210)

    def test_invalid(self):
        for start,end in [("11:00","12:00"), ("13:00",""), ("10:40","10:55"),
                          ("08:00","10:00"), ("bad","12:00")]:
            result = self.client.post("/delivery/new/", dict(self.data, start_1=start, end_1=end))
            self.assertTrue(result.context["form"].errors)
        self.assertFalse(Shift.objects.exists())

    def test_legacy_and_missing(self):
        old = Shift.objects.create(day=date(2026,12,24), minutes=90)
        url = f"/delivery/shift/{old.pk}/edit/"
        fields = dict(day=old.day, basis="net", revision=0, minutes=90, token=str(old.token))
        self.client.post(url, fields)
        old.refresh_from_db()
        self.assertEqual(calculate(old).minutes, 90)
        self.assertIsNone(old.extra)
        self.client.post(url, dict(fields, revision=1, start="12:00", end="13:00"))
        old.refresh_from_db()
        self.assertIsNone(old.minutes)
        self.assertEqual(calculate(old).minutes, 60)
        self.client.logout()
        self.assertEqual(self.client.post("/delivery/preview/", self.data).status_code, 302)

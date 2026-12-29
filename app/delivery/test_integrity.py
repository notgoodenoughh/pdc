from datetime import timedelta, date
from uuid import uuid4
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from unittest.mock import patch

from core.dates import today
from core.models import Workspace
from core.records import persist
from .goal_views import GoalForm
from .models import Shift, Goal, Payment
from .views import historical


class IntegrityTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.now = today()
        self.future = self.now + timedelta(days=1)
        self.quick = dict(token=uuid4(), revision=0, basis="net", amount=2350, price=60, burn=11,
                          km=100, start="22:00", end="02:00", zero_costs="on", day=self.now)

    def test_future_and_replay(self):
        data = self.quick | dict(day=self.future, capture_type="shift")
        self.assertContains(self.client.post("/delivery/new/", data), "будущ")
        self.assertEqual(self.client.post("/sync/",data).status_code, 422)
        self.assertContains(self.client.post("/delivery/payment/", data | {"kind":"fuel"}), "будущ")
        self.assertFalse(Shift.objects.exists() or Payment.objects.exists())
        for _ in range(2):
            self.assertEqual(self.client.post("/sync/",data | dict(day=self.now)).status_code, 200)
        self.assertEqual(Shift.objects.count(), 1)
        Shift.objects.create(day=self.future, amount=5000, minutes=60, km=0, bonus=0, withdrawal=0, extra=0)
        Payment.objects.create(day=self.future, kind="fuel", amount=500)
        response = self.client.get("/delivery/?period=all")
        self.assertEqual(response.context["stats"]["sums"]["result"],1690)
        self.assertEqual(response.context["stats"]["paid"],0)
        self.assertContains(response, "Проверить даты")
        self.assertIsNone(historical())
        export = self.client.get("/delivery/export/json/").json()
        self.assertTrue(export["shifts"][0]["future"])
        self.assertTrue(export["payments"][0]["future"])
        self.assertEqual(len(export["shifts"]),2)

    def test_workspace_midnight(self):
        Workspace.objects.update_or_create(pk=1,defaults={"zone":"Asia/Tokyo"})
        at = timezone.datetime.fromisoformat("2025-12-31T16:00:00+00:00")
        with patch("django.utils.timezone.now",return_value=at):
            self.assertEqual(self.client.post("/delivery/new/",self.quick | dict(day=date(2026,1,1))).status_code,302)
            self.assertContains(self.client.post("/delivery/new/",self.quick | dict(day=date(2026,1,2))),"будущ")

    def test_history_coverage(self):
        for extra in (dict(no_bonus="on"), dict(bonus=200), {}):
            self.assertEqual(self.client.post("/delivery/new/", self.quick | dict(token=uuid4()) | extra).status_code,302)
        self.assertEqual(historical()["bonus"],100)
        self.assertContains(self.client.get("/delivery/plans/new/?history=1"),"2 из 3")
        self.assertContains(self.client.post("/delivery/new/", self.quick | dict(no_bonus="on",bonus=30)), "бонус")

    def test_interleaved_goals(self):
        for kind in ("month","week","offer"):
            forms = [GoalForm(dict(first=self.now, last=self.now, amount=v, target=5,
                              revision=0, token=uuid4()), instance=Goal(kind=kind)) for v in (10000,20000)]
            self.assertTrue(all(f.is_valid() for f in forms))
            self.assertIsNotNone(persist(forms[0]))
            second = persist(forms[1])
            self.assertEqual(second is None,kind!="offer")
            self.assertEqual(Goal.objects.filter(kind=kind).count(),2 if kind=="offer" else 1)

    def test_goal_edit_restore_and_existing_duplicate(self):
        from .month_end import month_end
        data = dict(first=self.now, revision=0, amount=1500, token=uuid4())
        url = "/delivery/goals/new/month/"
        self.assertEqual(self.client.post(url, data).status_code, 302)
        goal = Goal.objects.get()
        edit = f"/delivery/goals/edit/{goal.pk}/"
        self.assertEqual(self.client.post(edit, data | dict(archived="on")).status_code, 302)
        self.assertEqual(self.client.post(url, data | dict(token=uuid4())).status_code, 302)
        self.assertContains(self.client.post(edit, data | dict(revision=1)), "уже есть цель")
        goal.refresh_from_db()
        self.assertTrue(goal.archived)
        Goal.objects.filter(pk=goal.pk).update(archived=False)
        self.assertContains(self.client.get("/delivery/goals/"), "есть несколько целей")
        self.assertIsNone(month_end(self.now, [])["target"])
        self.assertEqual(self.client.post(edit, data | dict(revision=1, archived="on")).status_code, 302)
        self.assertEqual(month_end(self.now, [])["target"], 1500)

from datetime import date
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase

from .models import Bill, Payment


class HistoryTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.info = dict(name="Личная связь", due="2025-01-15", amount=1000, scope="me",
                         token=uuid4(), revision=0)
        self.assertEqual(self.client.post("/bills/new/subscription/", self.info).status_code, 302)
        self.b = Bill.objects.get()

    def paid(self, scope=""):
        return self.client.get("/bills/?month=2025-01&scope=" + scope)

    def pay(self, amount, revision):
        data = dict(token=uuid4(), day=date(2025,1,16), amount=amount, revision=0, loan_revision=revision)
        path = f"/bills/{self.b.pk}/pay/"
        self.assertEqual(self.client.post(path, data).status_code, 302)
        self.assertEqual(self.client.post(path, data).status_code, 409)

    def test_move_and_reverse(self):
        self.pay(1000, 0)
        url = f"/bills/{self.b.pk}/"
        self.assertEqual(self.client.post(url+"edit/", self.info | dict(
            revision=1, due="2025-02-15", scope="ip", name="Связь ИП")).status_code, 302)
        self.pay(600, 2)
        for scope, amount in (("me", 1000), ("ip", 600), ("", 1600)):
            page = self.paid(scope)
            self.assertEqual(page.context["paid_total"], amount)
            self.assertEqual(page.context["year_paid"], amount)
        self.assertContains(self.paid("me"), "Личная связь")
        self.assertContains(self.client.get(url), "Личная связь")
        data = self.client.get("/bills/export/").json()["payment"]
        self.assertEqual([x["before"]["scope"] for x in data], ["ip","me"])
        self.assertEqual(self.client.post(url+"undo/", {"payment":data[0]["id"]}).status_code, 302)
        self.assertEqual(self.paid().context["paid_total"], 1000)

    def test_unknown_stays_unclassified(self):
        self.pay(1000, 0)
        p = Payment.objects.get()
        for snapshot in (p.before, p.after):
            snapshot.pop("scope", None)
            snapshot.pop("name", None)
        p.save()
        self.assertContains(self.paid(), "Раздел не подтверждён")
        self.assertEqual(self.paid().context["unknown_month"], 1000)
        self.assertEqual(self.paid().context["unknown_year"], 1000)
        exported = self.client.get("/bills/export/").json()["payment"][0]
        self.assertEqual(exported["recorded_scope"], "Раздел не подтверждён")
        self.assertIsNone(exported["recorded_name"])
        self.assertEqual(self.paid().context["paid_total"], 1000)
        for scope in ("me", "ip"):
            self.assertEqual(self.paid(scope).context["year_paid"], 0)

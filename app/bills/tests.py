from datetime import date
from decimal import Decimal as D
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase

from .models import Bill, Payment
from .plan import schedule, events


class BillsTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.data = dict(token=uuid4(), revision=0, name="Пример", due="2026-01-31",
                         scope="me", rate="12", balance=10000, months=2)

    def create(self):
        res = self.client.post("/bills/new/loan/", self.data)
        self.assertEqual(res.status_code, 302)
        return Bill.objects.get()

    def test_graph(self):
        b = self.create()
        rows = schedule(b)
        self.assertEqual(rows[0].amount, D("5075.12"))
        self.assertEqual(rows[0].interest, 100)
        self.assertEqual(rows[1].interest, D("50.25"))
        self.assertEqual(rows[1].amount, D("5075.13"))
        self.assertEqual(sum(r.principal for r in rows), 10000)
        self.assertEqual(rows[1].remaining, 0)
        self.assertEqual(rows[1].due, date(2026, 2, 28))
        b.rate = D(0)
        b.months = 3
        self.assertEqual(schedule(b)[-1].amount, D("3333.34"))
        b.months, b.amount = None, D("3000")
        self.assertEqual(schedule(b)[-1].amount, 1000)
        self.assertContains(self.client.get(f"/bills/{b.pk}/"), "График")

    def test_invalid(self):
        for changes in (dict(rate=-1), dict(months=0), dict(months=601),
                        dict(amount=100, months=""), dict(amount=500), dict(balance=0)):
            self.assertEqual(self.client.post("/bills/new/loan/", self.data | changes).status_code, 200)
        self.assertFalse(Bill.objects.exists())

    def test_pay(self):
        b = self.create()
        url = f"/bills/{b.pk}/pay/"
        data = dict(token=uuid4(), revision=0, day="2026-01-12", loan_revision=0,
                    amount=5000, remaining=5000, early="on", mode="short")
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(self.client.post(url, data).status_code, 409)
        b.refresh_from_db()
        self.assertEqual(b.due, date(2026, 1, 31))
        self.assertEqual(len(schedule(b)), 1)
        self.assertEqual(b.balance, 5000)
        payment = Payment.objects.get()
        self.assertContains(self.client.get("/bills/?month=2026-01"), "досрочно")
        compare = f"/bills/{b.pk}/compare/{payment.pk}/"
        page = self.client.get(compare)
        self.assertEqual(page.context["difference"], D("100.25"))
        self.assertEqual(page.context["after"]["end"], b.due)
        Bill.objects.filter(pk=b.pk).update(rate=0)
        self.assertEqual(self.client.get(compare).context["difference"], D("100.25"))
        Bill.objects.filter(pk=b.pk).update(rate=12)
        undo = f"/bills/{b.pk}/undo/"
        self.assertEqual(self.client.post(undo, {"payment": payment.pk}).status_code, 302)
        self.assertEqual(self.client.post(undo, {"payment": payment.pk}).status_code, 409)
        b.refresh_from_db()
        self.assertEqual(b.balance, 10000)
        self.assertEqual(len(schedule(b)), 2)
        self.assertEqual(self.client.post(url, data | dict(token=uuid4(), loan_revision=2, mode="lower")).status_code, 302)
        b.refresh_from_db()
        self.assertEqual(schedule(b)[0].amount, D("2537.56"))
        self.assertEqual(self.client.post(url, data | dict(token=uuid4(), loan_revision=3, early="", remaining=0)).status_code, 302)
        b.refresh_from_db()
        self.assertTrue(b.closed)

    def test_yearly_and_once(self):
        annual = Bill.objects.create(name="Сервис", kind="subscription", yearly=True,
                                     due=date(2024, 2, 29), anchor=29, amount=300)
        self.assertEqual(events(annual, date(2025, 2, 1), [])[0][0], date(2025, 2, 28))
        self.assertEqual(events(annual, date(2025, 3, 1), []), [])
        annual.kind = "once"
        self.assertEqual(events(annual, date(2025, 2, 1), []), [])

    def test_real_balance_is_required(self):
        b = self.create()
        data = dict(token=uuid4(), revision=0, day="2026-01-12", loan_revision=0,
                    amount=1000, early="on", mode="short")
        for value in ("", "5000", "12000"):
            response = self.client.post(f"/bills/{b.pk}/pay/", data | {"remaining": value})
            self.assertEqual(response.status_code, 200)
        b.refresh_from_db()
        self.assertEqual(b.balance, 10000)
        self.assertFalse(Payment.objects.exists())

    def test_tasks_and_year(self):
        from desk.models import Task
        from desk.calendar import occurrences
        task = Task.objects.create(title="Документы", due=date(2023, 1, 31), repeat="monthly", anchor=31)
        Task.objects.create(title="Закрытое дело", due=date(2024, 2, 1), completed="2024-02-01T00:00:00Z")
        Bill.objects.create(kind="regular", amount=100, due=date(2024, 2, 5), anchor=5, name="Связь")
        view = self.client.get("/bills/?month=2024-02")
        self.assertContains(view, "Документы")
        self.assertNotContains(view, "Закрытое дело")
        self.assertEqual(view.context["calendar"][-1][0], date(2024, 2, 29))
        self.assertEqual(view.context["year_plan"], 1100)
        self.assertEqual(view.context["plan_total"], 100)
        self.assertNotContains(self.client.get("/bills/?month=2024-02&scope=ip"), "Документы")
        task.repeat = "weekly"
        self.assertEqual(len(list(occurrences(task, date(2024, 2, 1), date(2024, 3, 1)))), 4)
        self.assertEqual(Task.objects.count(), 2)

    def test_calendar(self):
        params = dict(name="Связь", due="2024-01-31", amount="100,50", scope="ip", revision=0, token=uuid4())
        for _ in range(2):
            self.assertEqual(self.client.post("/bills/new/subscription/", params).status_code, 302)
        b = Bill.objects.get()
        self.assertEqual(events(b, date(2024, 2, 1), [])[0][0], date(2024, 2, 29))
        self.assertNotContains(self.client.get("/bills/?scope=me"), "Связь")
        self.assertContains(self.client.get("/bills/?scope=ip"), "Связь")
        for rev in (0, 1):
            res = self.client.post(f"/bills/{b.pk}/pay/", dict(day="2024-02-01", amount=100,
                                   token=uuid4(), revision=0, loan_revision=rev))
            self.assertEqual(res.status_code, 302)
        b.refresh_from_db()
        self.assertEqual(b.due, date(2024, 3, 31))
        self.assertEqual(len(self.client.get("/bills/export/").json()["payment"]), 2)
        self.client.logout()
        for path in ("/bills/", "/bills/export/", f"/bills/{b.pk}/pay/"):
            self.assertEqual(self.client.get(path).status_code, 302)


class DebtTests(TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.client.force_login(User.objects.create_user("owner"))
        self.card = dict(token=uuid4(), revision=0, name="Кредит", due="2026-03-31",
                         scope="me", rate="10", balance=50000, months=12)
        with patch("bills.views.today", return_value=date(2026, 1, 25)):
            for _ in range(2):
                self.assertEqual(self.client.post("/bills/new/loan/", self.card).status_code, 302)
        self.b = Bill.objects.get()
        self.assertEqual(self.b.readings.count(), 1)
        data = dict(token=uuid4(), revision=0, day="2026-02-04", loan_revision=0,
                    amount=5000, remaining=46000, early="on", mode="short")
        self.base = f"/bills/{self.b.pk}/"
        self.assertEqual(self.client.post(self.base + "pay/", data).status_code, 302)

    def report(self, scope="", start="2026-01-31"):
        res = self.client.get("/bills/trend/", {"from": start, "to": "2026-02-28", "scope": scope})
        return res.context["result"]

    def test_change_paid_and_missing(self):
        self.assertEqual(self.report()["paid"], 5000)
        self.assertEqual(self.report("me")["change"], 4000)
        self.assertEqual(self.report("ip")["items"], [])
        self.assertIsNone(self.report(start="2026-01-01")["change"])
        self.assertIsNone(self.report(start="2026-03-01"))
        self.client.post(self.base + "undo/", {"payment": Payment.objects.get().pk})
        self.assertEqual(self.report()["paid"], 0)
        self.assertIsNone(self.report()["change"])

    def test_edit_moves_loan_not_payment(self):
        from unittest.mock import patch
        with patch("bills.views.today", return_value=date(2026, 2, 20)):
            post = self.card | dict(revision=1, scope="ip", balance=45000)
            self.assertEqual(self.client.post(self.base + "edit/", post).status_code, 302)
            self.assertEqual(self.client.post(self.base + "edit/", post).status_code, 409)
        self.assertEqual(self.report()["change"], 5000)
        self.assertIsNone(self.report("me")["change"])
        self.assertEqual(self.report("me")["paid"], 5000)
        self.assertEqual(self.report("ip")["paid"], 0)
        self.assertIsNone(self.report("ip")["change"])
        self.assertEqual(len(self.client.get("/bills/export/").json()["balancereading"]), 2)


class ReceiptTests(TestCase):
    def test_receipt_identity_and_access(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from django.test import Client
        from drive.models import Folder, Blob
        from drive.views import receive
        with TemporaryDirectory() as tmp, self.settings(DATA=Path(tmp)):
            doc = receive(uuid4(), "Чек.pdf", None, 5, 0, b"Hello")
            b = Bill.objects.create(kind="once", name="Разовый", amount=1000, due="2026-01-01", anchor=1)
            p = Payment.objects.create(bill=b, amount=1000, day="2026-01-01", before={}, after={})
            path = f"/bills/{b.pk}/receipt/{p.pk}/"
            download = f"/files/{doc.pk}/download/"
            data = dict(document=doc.pk, revision=0)
            for url in (path, download, "/bills/export/", "/bills/trend/"):
                self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.client.post(path, data).status_code, 302)
            owner = User.objects.create_user("owner")
            protected = Client(enforce_csrf_checks=True)
            protected.force_login(owner)
            self.assertEqual(protected.post(path, data).status_code, 403)
            self.client.force_login(owner)
            self.assertContains(self.client.get(path, {"q": "чек"}), doc.name)
            for _ in range(2):
                self.assertEqual(self.client.post(path, data).status_code, 302)
            folder = Folder.objects.create(name="Архив")
            edit = f"/files/{doc.pk}/"
            self.assertEqual(self.client.post(edit, dict(name="Другой.pdf", folder=folder.pk,
                                                         token=doc.token, revision=0)).status_code, 302)
            self.assertContains(self.client.get(edit), f"#payment-{p.pk}")
            self.assertContains(self.client.get(f"/bills/{b.pk}/"), "Другой.pdf")
            exported = self.client.get("/bills/export/").json()
            self.assertEqual(exported["payment"][0]["receipt_id"], doc.pk)
            self.assertEqual(exported["receipts"][0]["folder_id"], folder.pk)
            self.assertEqual(Blob.objects.count(), 1)
            self.assertEqual(Payment.objects.count(), 1)
            for _ in range(2):
                self.assertEqual(self.client.post(path, dict(document="detach", revision=1)).status_code, 302)
            self.assertEqual(self.client.post(path, data).status_code, 409)
            self.assertIsNone(Payment.objects.get().receipt_id)
            response = self.client.get(download)
            self.assertEqual(b"".join(response.streaming_content), b"Hello")
            response.close()

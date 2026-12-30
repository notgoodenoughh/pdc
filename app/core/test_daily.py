from datetime import date, datetime, timezone
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase

from core.dates import today
from desk.deadline import suggest
from desk.models import Task, Memo
from delivery.models import Schedule, Shift
from delivery.finance import calculate, summarize
from bills.models import Bill, Payment
from drive.models import Document, Blob, Folder


class DailyTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("owner"))
        self.day = today()

    def test_paired(self):
        for amount, bonus, minutes in [(600, 200, 60), (1700, 0, 180), (900, None, 10), (600, 100, None)]:
            Shift.objects.create(day=self.day, amount=amount, bonus=bonus, pending=2000,
                                 minutes=minutes, withdrawal=0, extra=0, km=100, burn=10, price=50)
        s = summarize([calculate(x) for x in Shift.objects.all()], [])
        b = s["bonus_stats"]
        self.assertEqual((s["impact"], b["paid"], b["positive"]), (300, 2, 2))
        self.assertEqual((b["timed"], b["hourly"], b["base_hourly"], b["per_hour"]), (2,325,275,50))
        self.assertContains(self.client.get("/delivery/"), "Влияние за час")

    def test_focus(self):
        for i in range(5):
            Task.objects.create(title=str(i), due=self.day)
        for i in (100,200):
            Bill.objects.create(name=str(i), kind="once", due=self.day, anchor=self.day.day, amount=i)
        Schedule.objects.create(month=self.day.replace(day=1), days=[str(self.day)])
        response = self.client.get("/")
        self.assertEqual(response.context["due_sum"], 300)
        self.assertEqual(response.context["task_count"], 5)
        self.assertContains(response, "День выхода")
        Shift.objects.create(day=self.day)
        self.assertNotContains(self.client.get("/"), "День выхода")

    def test_deadlines(self):
        first = date(2026, 12, 31)
        for text, expected in [("завтра", 1), ("послезавтра", 2), ("через 3 дня", 3),
                               ("во вторник", 5), ("01.01.2027", 1), ("2027-01-03", 3)]:
            self.assertEqual(suggest(text, first), date(2027, 1, expected))
        for text in ("не завтра", "сегодня или завтра", "31.02.2027", "12.50", "в четверг"):
            self.assertIsNone(suggest(text, first))
        m = Memo.objects.create(text="Завтра на почту")
        Memo.objects.filter(pk=m.pk).update(created=datetime(2026,12,30,23,tzinfo=timezone.utc))
        path = f"/desk/task/?memo={m.pk}"
        self.assertContains(self.client.get(path), 'value="2027-01-01"')
        self.assertFalse(Task.objects.exists())
        self.assertFalse(Memo.objects.get().processed)
        data = dict(title="Почта", due="2027-01-02", token=uuid4(), revision=0)
        self.assertEqual(self.client.post(path, data).status_code, 302)
        self.assertEqual(Task.objects.get().due, date(2027,1,2))
        self.assertTrue(Memo.objects.get().processed)

    def test_files(self):
        folder = Folder.objects.create(name="Дом")
        docs = [Document.objects.create(name=name, folder=folder if i==3 else None,
                    blob=Blob.objects.create(size=i, digest=str(i)*64))
                for i,name in enumerate(["Чек.PDF","Фото.jpg","Чек.pdf.exe","Чек.pdf"],1)]
        def items(query):
            return list(self.client.get("/files/?"+query).context["page"])
        self.assertEqual(items("type=pdf&q=чек&sort=size"), [docs[3],docs[0]])
        self.assertEqual(items("type=images&loose=1"), [docs[1]])
        self.assertEqual(items(f"type=pdf&folder={folder.pk}"), [])
        bill = Bill.objects.create(kind="once", anchor=1, due=self.day, amount=50)
        for _ in range(2):
            Payment.objects.create(day=self.day,bill=bill,receipt=docs[0],amount=25,before={},after={})
        self.assertEqual(items("type=receipts"), [docs[0]])

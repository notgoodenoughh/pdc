from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase
from core.dates import today
from .models import Paycheck


class Wages(TestCase):
    def test_income(self):
        path = "/bills/salary/"
        self.assertEqual(self.client.get(path).status_code, 302)
        self.client.force_login(User.objects.create_user("owner"))
        self.assertContains(self.client.get(path), "Выплата с работы")
        day = today()
        def pay(amount, kind, when=day):
            return dict(token=str(uuid4()), revision=0, kind=kind, day=when, amount=amount)
        for bad in [pay("0", "salary"), pay("1", "advance", day+timedelta(days=1))]:
            self.assertContains(self.client.post(path, bad), "errorlist")
        first = pay("123,45", "advance")
        for entry in [first, first, pay("300", "salary"), pay("10", "salary", day.replace(day=1)-timedelta(days=1))]:
            self.assertEqual(self.client.post(path, entry).status_code, 302)
        self.assertEqual(self.client.get("/").context["wages"], Decimal("423.45"))
        self.assertEqual(self.client.get("/bills/").context["wages_total"], Decimal("423.45"))
        self.assertNotContains(self.client.get("/bills/?scope=ip"), 'id="salary"')
        self.assertEqual(len(self.client.get("/bills/export/").json()["paycheck"]), 3)
        edit = path+str(Paycheck.objects.get(token=first["token"]).pk)+"/"
        self.assertEqual(self.client.post(edit, dict(first, amount="100")).status_code, 302)
        self.assertEqual(self.client.post(edit, first).status_code, 409)
        self.assertEqual(self.client.get("/").context["wages"], Decimal("400"))

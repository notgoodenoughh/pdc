from decimal import Decimal
from django import forms
from core.dates import today
from core.records import RecordForm
from .models import Bill, Payment, Paycheck
from .plan import schedule, month


class BillForm(RecordForm):
    extra_fields = ("kind", "anchor")

    class Meta:
        model = Bill
        fields = ["name", "scope", "due", "balance", "rate", "months", "amount", "yearly", "closed"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        b = self.instance
        if not b.pk:
            self.fields.pop("closed")
        if b.kind == "loan":
            self.fields["rate"].required = self.fields["balance"].required = True
            self.fields["amount"].label = "Или фиксированный платёж, ₽"
        else:
            for field in ("balance", "rate", "months"):
                self.fields.pop(field)
            self.fields["amount"].required = True
        if b.kind not in ("regular", "subscription"):
            self.fields.pop("yearly")

    def clean_due(self):
        day = self.cleaned_data["due"]
        if day.year > 9948:
            raise forms.ValidationError("Проверьте год.")
        if self.instance.due != day:
            self.instance.anchor = day.day
        return day

    def clean(self):
        data = super().clean()
        if self.instance.kind == "loan" and not data.get("closed"):
            if not data.get("balance"):
                self.add_error("balance", "Для открытого кредита нужен положительный остаток.")
            if bool(data.get("months")) == bool(data.get("amount")):
                self.add_error("months", "Заполните одно поле — число платежей или сумму платежа.")
        return data


class PayForm(RecordForm):
    loan_revision = forms.IntegerField(widget=forms.HiddenInput, min_value=0)
    remaining = forms.DecimalField(label="Остаток по банку после оплаты, ₽", decimal_places=2, max_digits=13, min_value=0)
    mode = forms.ChoiceField(label="После оплаты", choices=[
        ("same", "Сохранить текущий вариант"), ("short", "Сократить срок"),
        ("lower", "Уменьшить платёж")])

    class Meta:
        model = Payment
        fields = ["day", "amount", "early"]

    def __init__(self, bill, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.update(loan_revision=bill.revision, day=today(), mode="same")
        if bill.kind != "loan":
            for key in ("remaining", "mode", "early"):
                self.fields.pop(key)
            self.initial["amount"] = bill.amount

    def clean_day(self):
        day = self.cleaned_data["day"]
        if day > today():
            raise forms.ValidationError("Фактическая оплата не может быть в будущем.")
        return day


def apply_payment(b, data):
    if b.kind == "once":
        b.closed = True
        return
    if b.kind == "loan":
        rows = schedule(b)
        previous = b.balance
        b.balance = data["remaining"]
        if not Decimal(0) <= previous - b.balance <= data["amount"]:
            raise ValueError("Сверьте остаток. Снижение долга не может превышать внесённую сумму.")
        if not b.balance:
            b.closed = True
            return
        if data.get("early") and previous == b.balance:
            raise ValueError("Досрочное погашение должно уменьшать основной долг.")
        if data["mode"] == "short":
            b.amount, b.months = rows[0].amount, None
        elif data["mode"] == "lower" or (data["mode"] == "same" and b.months):
            b.amount, b.months = None, max(1, len(rows) - int(not data["early"]))
    if not data.get("early"):
        b.due = month(b.due, 12 if b.yearly else 1, b.anchor)
    schedule(b)


class PaycheckForm(RecordForm):
    class Meta:
        model = Paycheck
        fields = ["kind", "amount", "day", "archived"]

    def clean_day(self):
        day = self.cleaned_data["day"]
        if day > today() or day.year < 2:
            raise forms.ValidationError("Укажите фактическую дату поступления.")
        return day

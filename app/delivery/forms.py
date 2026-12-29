import re
from datetime import time
from decimal import Decimal
from .periods import interval_minutes, today
from django import forms
from .models import Shift, Defaults, Payment, Scenario
from .records import RecordForm

PARAMS = "burn price wear tax_rate withdrawal_rate"
MONEY = "basis amount service park tax withdrawal bonus pending extra"
CAR = "Расход и автомобиль"
FEES = "Комиссии, налог и вывод"


class DefaultsForm(RecordForm):
    sections = [("", PARAMS)]

    class Meta:
        model = Defaults
        fields = PARAMS.split()


class TermsForm(RecordForm):
    zeros = forms.BooleanField(required=False, label=(
        "Пустые бонус и прочие расходы — 0 ₽. Вывод без суммы и ставки — 0 ₽."))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tips = {
            "bonus": "На той же основе, что и итог. Входит в него, повторно не прибавляется.",
            "pending": "Только для справки. Не включайте ожидаемое в итог.",
            "extra": "Без топлива, ремонта, вывода и отдельных платежей.",
            "withdrawal": "Точная сумма заменяет расчёт по ставке. Общий вывод распределите один раз.",
            "tax": "После налога — только для справки. До налога заменяет процент.",
            "tax_rate": "Только для суммы до налога. База — после комиссий.",
            "service": "Вычитается только при вводе до комиссий.",
            "park": "Если все комиссии одной суммой, укажите её один раз и 0 во втором поле.",
            "litres": "Приоритет над расчётом по пробегу. Не объём заправки.",
            "minutes": "Для сравнения доходности за час."}
        for key, tip in tips.items():
            if key in self.fields:
                self.fields[key].help_text = tip

    def clean(self):
        data = super().clean()
        if data.get("zeros"):
            for name in ("extra", "bonus", "withdrawal"):
                if name == "withdrawal" and data.get("withdrawal_rate") is not None:
                    continue
                if name in data and data[name] is None:
                    data[name] = Decimal(0)
        if (data.get("per_order") is None and data.get("amount") is not None
                and (data.get("bonus") or 0) > data["amount"]):
            self.add_error("bonus", "Включённый бонус превышает итог.")
        return data


class ActualDate:
    def clean_day(self):
        day = self.cleaned_data["day"]
        if day > today():
            raise forms.ValidationError("Дата в будущем. Для плана используйте календарь целей.")
        return day


class ShiftForm(ActualDate, TermsForm):
    no_bonus = forms.BooleanField(required=False, label="Без бонуса")
    extra_fields = ("extra_times",)
    zero_costs = forms.BooleanField(required=False, label="Пустые расходы и вывод без ставки считать нулевыми")
    sections = [("Бонусы и расходы", "bonus pending extra withdrawal zero_costs"),
                ("Комментарий и оценка", "comment estimated"),
                (CAR, "litres burn price wear"),
                (FEES, "basis service park tax tax_rate withdrawal_rate")]

    class Meta:
        model = Shift
        fields = (PARAMS + " " + MONEY + " day start end minutes orders handoffs km litres comment estimated").split()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["amount"].label = "Итог Яндекс Про, ₽"
        self.fields["km"].label = "Пробег, км"
        self.fields["zero_costs"].initial = not self.instance.pk
        self.fields["minutes"].widget = forms.HiddenInput()
        self.pairs = [(self["start"], self["end"])]
        if self.is_bound:
            keys = sorted({int(m[1]) for k in self.data
                           if (m := re.fullmatch(r"(?:start|end)_([1-9][0-9]{0,3})", k))})
            rows = [(i, "", "") for i in keys]
        else:
            rows = [(i, *pair) for i, pair in enumerate(self.instance.extra_times, 1)]
        for index, start, end in rows:
            names = [f"start_{index}", f"end_{index}"]
            for name, value in zip(names, (start, end)):
                self.fields[name] = forms.TimeField(required=False, initial=value,
                    widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}))
            self.pairs.append(tuple(self[name] for name in names))

    def clean(self):
        data = super().clean()
        if data.get("no_bonus"):
            if data.get("bonus"):
                self.add_error("bonus", "Снимите отметку «Без бонуса» или очистите сумму бонуса.")
            else:
                data["bonus"] = Decimal(0)
        if data.get("zero_costs"):
            if data.get("extra") is None:
                data["extra"] = Decimal(0)
            if data.get("withdrawal") is None and data.get("withdrawal_rate") is None:
                data["withdrawal"] = Decimal(0)
        if self.instance.pk and "handoffs" not in self.data:
            data["handoffs"] = self.instance.handoffs
        pairs = []
        for left, right in self.pairs:
            start, end = data.get(left.name), data.get(right.name)
            if start is None and end is None:
                continue
            if start is None or end is None:
                raise forms.ValidationError("Укажите оба времени или оставьте промежуток пустым.")
            pairs.append([start.strftime("%H:%M"), end.strftime("%H:%M")])
        if pairs:
            try:
                interval_minutes(pairs)
            except ValueError as exc:
                raise forms.ValidationError(str(exc)) from exc
            if data.get("minutes") is not None and data["minutes"] != self.instance.minutes:
                raise forms.ValidationError("Укажите только время начала и окончания.")
            data.update(start=time.fromisoformat(pairs[0][0]), end=time.fromisoformat(pairs[0][1]), minutes=None)
        self.instance.extra_times = pairs[1:]
        return data


class PaymentForm(ActualDate, RecordForm):
    sections = [("", "day kind amount comment")]

    class Meta:
        model = Payment
        fields = "day kind amount comment".split()

    def clean_amount(self):
        if self.cleaned_data["amount"] <= 0:
            raise forms.ValidationError("Укажите положительную сумму.")
        return self.cleaned_data["amount"]


class ScenarioForm(TermsForm):
    sections = [("", "name shifts weeks additional goal desired minutes orders km"),
                ("Доход за смену", "basis amount bonus include_bonus per_order growth zeros"),
                (CAR, "burn price wear extra"),
                (FEES, "service park commission_rate tax tax_rate withdrawal withdrawal_rate")]

    class Meta:
        model = Scenario
        fields = (PARAMS + " " + MONEY.replace(" pending", "") +
                  " name shifts weeks additional goal desired minutes orders km include_bonus per_order growth commission_rate").split()

    def clean(self):
        data = super().clean()
        if (data.get("growth") or 0) < -100:
            self.add_error("growth", "Снижение не может превышать 100%.")
        if data.get("commission_rate") is not None and data.get("basis") != "gross":
            self.add_error("commission_rate", "Для процента комиссии введите валовой доход до удержаний.")
        if data.get("per_order") is not None and data.get("orders") is None:
            self.add_error("orders", "Для расчёта по заказам укажите количество.")
        if data.get("per_order") is None and data.get("amount") is None:
            self.add_error("amount", "Укажите итог или ставку за заказ.")
        if data.get("bonus") is None:
            self.add_error("bonus", "Для сравнения укажите бонус или подтвердите ноль.")
        return data

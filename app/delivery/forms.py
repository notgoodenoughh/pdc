from decimal import Decimal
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
            "minutes": "Или укажите начало и конец ниже."}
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


class ShiftForm(TermsForm):
    sections = [("", "day amount orders km minutes zeros"),
                ("Время вместо минут и комментарий", "start end comment estimated"),
                ("Бонусы и расходы", "bonus pending extra withdrawal"),
                (CAR, "litres burn price wear"),
                (FEES, "basis service park tax tax_rate withdrawal_rate")]

    class Meta:
        model = Shift
        fields = (PARAMS + " " + MONEY + " day start end minutes orders km litres comment estimated").split()

    def clean(self):
        data = super().clean()
        if data.get("minutes") is not None and (data.get("start") or data.get("end")):
            self.add_error("minutes", "Оставьте длительность или время начала и окончания.")
        return data


class PaymentForm(RecordForm):
    sections = [("", "day kind amount comment")]

    class Meta:
        model = Payment
        fields = "day kind amount comment".split()

    def clean_amount(self):
        if self.cleaned_data["amount"] <= 0:
            raise forms.ValidationError("Укажите положительную сумму.")
        return self.cleaned_data["amount"]


class ScenarioForm(TermsForm):
    sections = [("", "name shifts weeks additional goal minutes orders km"),
                ("Доход за смену", "basis amount bonus include_bonus per_order growth zeros"),
                (CAR, "burn price wear extra"),
                (FEES, "service park commission_rate tax tax_rate withdrawal withdrawal_rate")]

    class Meta:
        model = Scenario
        fields = (PARAMS + " " + MONEY.replace(" pending", "") +
                  " name shifts weeks additional goal minutes orders km include_bonus per_order growth commission_rate").split()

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

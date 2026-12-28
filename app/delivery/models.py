from django.db import models
from django.core.validators import MaxValueValidator
from .base import Record, Trip, quantity


def rate(label):
    return quantity(label, maximum=100)


class Parameters(Record):
    burn = quantity("Расход, л/100 км")
    price = quantity("Цена, ₽/л")
    wear = quantity("Резерв износа, ₽/км")
    tax_rate = rate("Налог, %")
    withdrawal_rate = rate("Вывод, % от суммы после налога")

    class Meta:
        abstract = True


class Defaults(Parameters):
    pass


class Terms(Parameters):
    basis = models.CharField("Что введено", max_length=12, default="net", choices=[
        ("day", "После комиссий, до налога"),
        ("gross", "До комиссий и налога"),
        ("net", "Яндекс Про · после комиссий и налога")])
    amount = quantity("Итог с выплаченным бонусом, ₽")
    service = quantity("Комиссия Яндекса, ₽")
    park = quantity("Комиссия парка, ₽")
    tax = quantity("Точный налог, ₽")
    withdrawal = quantity("Вывод за эту смену, ₽")
    bonus = quantity("Выплачено в составе итога, ₽")
    pending = quantity("Ожидается сверх итога, ₽")
    extra = quantity("Прочие расходы смены, ₽")
    formula = models.PositiveSmallIntegerField(default=1, editable=False)

    class Meta:
        abstract = True


class Shift(Trip, Terms):
    extra_times = models.JSONField(default=list, editable=False)

    @property
    def intervals(self):
        if not (self.start and self.end):
            return []
        return [[self.start.strftime("%H:%M"), self.end.strftime("%H:%M")], *self.extra_times]

    @property
    def interval_text(self):
        return " · ".join(f"{a}–{b}" for a, b in self.intervals)

    estimated = models.BooleanField("Есть оценочные данные", default=False)

    class Meta:
        ordering = ["-day", "-pk"]


class Payment(Record):
    day = models.DateField("Дата платежа")
    kind = models.CharField("Назначение", max_length=16, choices=[
        ("fuel", "Заправка"), ("repair", "Ремонт и обслуживание"),
        ("tax", "Налог, не удержанный в итоге"), ("other", "Другие отдельные расходы")])
    amount = models.DecimalField("Оплачено, ₽", decimal_places=2, max_digits=12)
    comment = models.CharField("Комментарий", max_length=300, blank=True)
    archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["-day", "-pk"]


class Scenario(Terms):
    name = models.CharField("Название", max_length=80)
    weeks = models.PositiveIntegerField("Недель", default=1, validators=[MaxValueValidator(520)])
    shifts = models.PositiveIntegerField("Смен в неделю", default=1, validators=[MaxValueValidator(100)])
    additional = models.PositiveIntegerField("Ещё смен за период", default=0, validators=[MaxValueValidator(999)])
    minutes = models.PositiveIntegerField("Минут за смену", blank=True, null=True)
    orders = models.PositiveIntegerField("Заказов за смену", blank=True, null=True)
    km = quantity("Пробег за смену, км")
    per_order = quantity("Вместо итога — ₽ за заказ без бонуса")
    commission_rate = rate("Вместо сумм комиссий — % от валового дохода")
    growth = models.DecimalField("Изменение заработка без бонуса, %", max_digits=6, decimal_places=2,
                                 blank=True, null=True)
    goal = quantity("Цель за период, ₽")
    include_bonus = models.BooleanField("Учитывать бонус", default=True)

    class Meta:
        ordering = ["-updated"]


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


class Schedule(Record):
    month = models.DateField(unique=True)
    days = models.JSONField(default=list, blank=True)


class Goal(Record):
    kind = models.CharField(max_length=8, choices=[
        ("week", "Неделя"), ("month", "Месяц"), ("offer", "Яндекс Про")])
    first = models.DateField("Начало")
    last = models.DateField("Последний день")
    amount = models.DecimalField("Цель, ₽", decimal_places=2, max_digits=12)
    target = models.PositiveIntegerField("Нужно вручений", null=True, blank=True)
    checked = models.DateField("На конец дня", null=True, blank=True)
    confirmed = models.PositiveIntegerField("Зачтено с начала цели", null=True, blank=True)
    archived = models.BooleanField("Убрать в архив", default=False)

    class Meta:
        ordering = ["last", "pk"]


class CounterReading(models.Model):
    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="readings")
    recorded = models.DateTimeField(auto_now_add=True)
    day = models.DateField(null=True)
    total = models.PositiveIntegerField(null=True)
    delta = models.IntegerField(null=True)

    class Meta:
        ordering = ["-pk"]

    @classmethod
    def capture(cls, goal):
        if goal.kind != "offer":
            return
        prev = goal.readings.first()
        if (goal.checked, goal.confirmed) == ((prev.day, prev.total) if prev else (None, None)):
            return
        delta = None
        if prev and prev.total is not None and goal.confirmed is not None:
            delta = goal.confirmed - prev.total
        cls.objects.create(goal=goal, day=goal.checked, total=goal.confirmed, delta=delta)


class Shift(Trip, Terms):
    handoffs = models.PositiveIntegerField("Вручения", null=True, blank=True)
    extra_times = models.JSONField(default=list, editable=False)

    @property
    def goal_count(self):
        return self.handoffs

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
    desired = quantity("Желаемый остаток за час, ₽")
    goal = quantity("Цель за период, ₽")
    include_bonus = models.BooleanField("Учитывать бонус", default=True)

    class Meta:
        ordering = ["-updated"]


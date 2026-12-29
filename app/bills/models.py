from decimal import Decimal
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from core.record import Record


class Paycheck(Record):
    day = models.DateField("Дата поступления")
    kind = models.CharField("Выплата", max_length=8, choices=[("salary", "Зарплата"), ("advance", "Аванс")])
    amount = models.DecimalField("Получено на руки, ₽", max_digits=13, decimal_places=2,
                                 validators=[MinValueValidator(Decimal("0.01"))])
    archived = models.BooleanField("Убрать из итогов", default=False)

    class Meta:
        ordering = ["-day", "-pk"]

    @classmethod
    def in_month(cls, day):
        return cls.objects.filter(day__year=day.year, day__month=day.month, archived=False)


class Bill(Record):
    kind = models.CharField("Тип", max_length=12, choices=[
        ("loan", "Кредит / Сплит"), ("subscription", "Подписка"),
        ("regular", "Постоянный расход"), ("once", "Разовый платёж")])
    name = models.CharField("Название", max_length=110)
    scope = models.CharField("Раздел", max_length=8, choices=[("me", "Личное"), ("ip", "ИП")], default="me")
    due = models.DateField("Ближайший платёж")
    anchor = models.PositiveSmallIntegerField()
    amount = models.DecimalField("Платёж, ₽", max_digits=13, decimal_places=2, null=True, blank=True,
                                 validators=[MinValueValidator(Decimal("0.01"))])
    yearly = models.BooleanField("Раз в год вместо месяца", default=False)
    balance = models.DecimalField("Остаток основного долга, ₽", max_digits=13, decimal_places=2, null=True, blank=True,
                                  validators=[MinValueValidator(0)])
    rate = models.DecimalField("Годовая ставка, %", max_digits=6, decimal_places=3, null=True, blank=True,
                               validators=[MinValueValidator(0)])
    months = models.PositiveSmallIntegerField("Осталось платежей", null=True, blank=True,
                                             validators=[MinValueValidator(1), MaxValueValidator(600)])
    closed = models.BooleanField("Закрыто", default=False)

    class Meta:
        ordering = ["due", "pk"]


def scope_label(before):
    return {"ip": "ИП", "me": "Личные"}.get(before.get("scope"), "Раздел не подтверждён")


class Payment(Record):
    bill = models.ForeignKey(Bill, on_delete=models.PROTECT, related_name="payments")
    day = models.DateField("Дата оплаты")
    amount = models.DecimalField("Внесено, ₽", max_digits=13, decimal_places=2,
                                 validators=[MinValueValidator(Decimal("0.01"))])
    early = models.BooleanField("Досрочное погашение", default=False)
    before = models.JSONField()
    after = models.JSONField()
    reversed_at = models.DateTimeField(null=True)
    receipt = models.ForeignKey("drive.Document", null=True, blank=True,
                                on_delete=models.PROTECT, related_name="receipt_payments")

    @property
    def recorded_scope(self):
        return scope_label(self.before)

    class Meta:
        ordering = ["-pk"]


class BalanceReading(models.Model):
    """Только подтверждения из карточки. Остатки при оплатах уже есть в Payment."""
    bill = models.ForeignKey(Bill, on_delete=models.PROTECT, related_name="readings")
    revision = models.PositiveIntegerField()
    day = models.DateField()
    name = models.CharField(max_length=110)
    scope = models.CharField(max_length=8)
    balance = models.DecimalField(max_digits=13, decimal_places=2, null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("bill", "revision"), name="bill_reading_revision")]

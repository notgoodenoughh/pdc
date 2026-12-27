from django.db import models
from django.core.validators import MinValueValidator
from decimal import Decimal
from core.record import Record


class Car(Record):
    make = models.CharField("Марка", max_length=60, blank=True)
    model = models.CharField("Модель", max_length=80, blank=True)
    year = models.PositiveSmallIntegerField("Год выпуска", blank=True, null=True,
                                             validators=[MinValueValidator(1886)])
    odometer = models.PositiveIntegerField("Исходный пробег, км", blank=True, null=True)
    engine = models.CharField("Двигатель", max_length=80, blank=True)
    gearbox = models.CharField("Коробка передач", max_length=60, blank=True)
    fuel = models.CharField("Топливо", max_length=40, blank=True)
    obd = models.CharField("OBD2", choices=[("yes", "Есть адаптер"), ("no", "Нет адаптера")],
                           blank=True, max_length=3)
    note = models.TextField("Заметки", max_length=3000, blank=True)


class Entry(Record):
    TYPES = [("fuel", "Заправка"), ("oil", "Масло и фильтры"), ("service", "Плановое ТО"),
             ("repair", "Ремонт"), ("insurance", "Страховка"), ("fine", "Штраф"),
             ("meter", "Пробег"), ("other", "Другое")]
    day = models.DateField("Дата")
    kind = models.CharField("Событие", choices=TYPES, max_length=10)
    odometer = models.PositiveIntegerField("Одометр, км", blank=True, null=True)
    paid = models.DecimalField("Оплачено, ₽", max_digits=12, decimal_places=2, blank=True,
                               null=True, validators=[MinValueValidator(0)])
    litres = models.DecimalField("Залито, л", max_digits=8, decimal_places=3, blank=True, null=True,
                                 validators=[MinValueValidator(Decimal("0.001"))])
    station = models.CharField("АЗС", max_length=100, blank=True)
    full = models.BooleanField("До полного бака", default=False)
    note = models.TextField("Что сделано или предстоит", max_length=12000, blank=True)
    due = models.DateField("Напомнить с даты", blank=True, null=True)
    next_km = models.PositiveIntegerField("Напомнить при пробеге, км", blank=True, null=True)
    work_km = models.PositiveIntegerField("Из них доставка, км с предыдущего показания", blank=True, null=True)
    settled = models.BooleanField("Напоминание выполнено", default=False)

    class Meta:
        ordering = ["-day", "-pk"]

import uuid
from decimal import Decimal
from django.core.validators import MinValueValidator
from django.db import models


class Record(models.Model):
    token = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    revision = models.PositiveIntegerField(default=0, editable=False)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def quantity(label, places=2, maximum=None):
    validators = [MinValueValidator(Decimal(0))]
    if maximum is not None:
        from django.core.validators import MaxValueValidator
        validators.append(MaxValueValidator(maximum))
    return models.DecimalField(label, decimal_places=places, max_digits=12,
                               blank=True, null=True, validators=validators)


class Trip(Record):
    day = models.DateField("Дата начала")
    start = models.TimeField("Начало", blank=True, null=True)
    end = models.TimeField("Окончание", blank=True, null=True,
                           help_text="Если раньше начала, смена заканчивается на следующий день.")
    minutes = models.PositiveIntegerField("Длительность, мин", blank=True, null=True)
    orders = models.PositiveIntegerField("Заказы", blank=True, null=True)
    km = quantity("Рабочий пробег, км")
    litres = quantity("Израсходовано, л", 3)
    comment = models.TextField("Комментарий", blank=True, max_length=2000)
    archived = models.BooleanField(default=False)

    class Meta:
        abstract = True

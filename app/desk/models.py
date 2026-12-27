from django.db import models
from core.record import Record


class Memo(Record):
    text = models.TextField("Запись", max_length=16000, blank=True)
    filename = models.CharField(max_length=180, blank=True)
    content = models.BinaryField(null=True)
    processed = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created", "-pk"]


class Task(Record):
    title = models.CharField("Задача", max_length=200)
    due = models.DateField("Срок", blank=True, null=True)
    repeat = models.CharField("Повторять", max_length=10, blank=True,
                              choices=[("daily", "Ежедневно"), ("weekly", "Еженедельно"),
                                       ("monthly", "Ежемесячно"), ("yearly", "Ежегодно")])
    anchor = models.PositiveSmallIntegerField(null=True)
    completed = models.DateTimeField(null=True)
    source = models.ForeignKey(Memo, null=True, on_delete=models.PROTECT)

    class Meta:
        ordering = [models.F("due").asc(nulls_last=True), "pk"]

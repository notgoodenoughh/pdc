from django.db import models


class Workspace(models.Model):
    title = models.CharField("Название пространства", max_length=48, default="Моё пространство")
    zone = models.CharField("Часовой пояс", max_length=64, default="Europe/Moscow")
    note = models.TextField("Блокнот", blank=True, max_length=5000)
    revision = models.PositiveIntegerField(default=0)
    updated = models.DateTimeField(auto_now=True)


class LoginWindow(models.Model):
    start = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)

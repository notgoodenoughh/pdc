"""Вхождения открытых задач в месяце. Ничего не создаём до фактического выполнения."""
from calendar import monthrange
from datetime import timedelta

from django.db.models import Q

from .models import Task


def occurrences(task, start, end):
    day = task.due
    if not task.repeat:
        if start <= day < end:
            yield day
    elif task.repeat in ("daily", "weekly"):
        step = 1 if task.repeat == "daily" else 7
        offset = max(0, ((start - day).days + step - 1) // step * step)
        for n in range(offset, (end - day).days, step):
            yield day + timedelta(days=n)
    elif task.repeat == "monthly" or day.month == start.month:
        last = monthrange(start.year, start.month)[1]
        candidate = start.replace(day=min(task.anchor or day.day, last))
        if candidate >= day:
            yield candidate


def deadlines(start, end):
    tasks = Task.objects.filter(completed__isnull=True, due__lt=end).filter(
        Q(due__gte=start) | ~Q(repeat=""))
    for task in tasks:
        for day in occurrences(task, start, end):
            yield day, None, task

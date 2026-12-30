"""Выходы и темп для плана месяца."""
from datetime import timedelta
from decimal import Decimal as D
from .finance import calculate, ratio
from .models import Schedule, Shift, Payment


def facts(section):
    rows = [calculate(s) for s in Shift.objects.filter(day__range=section, archived=False)]
    payments = Payment.objects.filter(day__range=section, archived=False)
    return rows, payments


def planning(start, today, worked):
    """Базовый темп на один рабочий день без будущих бонусов."""
    first = max(today,start)
    last = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    selected = set(Schedule.objects.filter(month=start).values_list("days",flat=True).first() or [])
    days = [(first+timedelta(days=i)) for i in range((last-first).days+1)]
    days = [(d, d.isoformat() in selected) for d in days if d not in worked]
    history = Shift.objects.filter(archived=False,day__range=(today-timedelta(days=89),today))
    groups = {}
    for shift in history:
        groups.setdefault(shift.day,[]).append(calculate(shift))
    usable = [rows for rows in groups.values() if all(r.without is not None for r in rows)]
    total = sum((r.without for rows in usable for r in rows),D(0))
    timed = [rows for rows in usable if all(r.minutes and r.minutes>0 for r in rows)]
    duration = sum(r.minutes for rows in timed for r in rows)
    earnings = sum((r.without for rows in timed for r in rows),D(0))
    return dict(earnings=earnings, minutes=duration, timed=len(timed), days=days, count=len(usable), samples=len(groups),
                average=ratio(total,len(usable)) if usable else None,
                hourly=ratio(earnings,duration,60) if duration else None)

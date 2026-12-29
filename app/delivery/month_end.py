"""Текущий месяц. Полученные деньги сохраняются в обоих вариантах."""
from calendar import monthrange
from datetime import date
from decimal import Decimal as D, ROUND_CEILING

from .finance import calculate, precise
from .models import Goal, Schedule, Shift


@precise
def projection(actual, target, amount, minutes, shifts):
    end = actual if not shifts else None
    if actual is not None and amount is not None:
        end = actual + amount * shifts
    gap = None if target is None or end is None else end - target
    needed = duration = None
    if target is not None and actual is not None:
        if actual >= target:
            needed = duration = 0
        elif amount is not None and amount > 0:
            remaining = target - actual
            needed = int((remaining / amount).to_integral_value(rounding=ROUND_CEILING))
            if minutes:
                duration = int((remaining * minutes / amount).to_integral_value(rounding=ROUND_CEILING))
    return dict(end=end, gap=gap, needed=needed, duration=duration)


@precise
def month_end(now, scenarios):
    first = now.replace(day=1)
    last = now.replace(day=monthrange(now.year, now.month)[1])
    history = [calculate(s) for s in Shift.objects.filter(day__range=(first, now), archived=False)]
    known = [r.result for r in history if r.result is not None]
    actual = sum(known, D(0)) if len(known) == len(history) else None
    used = {r.item.day for r in history}
    available = (last - now).days + int(now not in used)
    plan = Schedule.objects.filter(month=first).first()
    dates = sorted({date.fromisoformat(d) for d in plan.days} if plan else set())
    dates = [d for d in dates if now <= d <= last and d not in used]
    goals = list(Goal.objects.filter(kind="month", first=first, archived=False)[:2])
    goal = goals[0] if len(goals) == 1 else None
    target = goal.amount if goal else None
    variants = []
    for row in scenarios:
        count = min(row.count, available)
        options = [("По сценарию", count)]
        if plan and len(dates) != count:
            options.append(("По календарю", len(dates)))
        for label, n in options:
            variants.append(dict(name=row.item.name, pk=row.item.pk, label=label, n=n,
                                 time=row.minutes*n if row.minutes else None,
                                 base=projection(actual, target, row.result, row.minutes, n),
                                 plain=projection(actual, target, row.without, row.minutes, n)))
    return dict(duplicate=len(goals)>1, actual=actual, known=len(known), missing=len(history)-len(known), last=last,
                target=target, dates=dates, available=available, variants=variants)

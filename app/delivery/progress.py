"""План выходов и прогнозы. Никаких записей в финансовой истории."""
from datetime import date, timedelta
from decimal import Decimal as D, ROUND_CEILING
from math import ceil

from .finance import calculate, precise, ratio
from .models import Goal, Schedule, Shift


@precise
def progress(goal, rows, schedule, now):
    offer = goal.kind == "offer"
    manual = offer and goal.confirmed is not None
    shifts = [r for r in rows if goal.first <= r.item.day <= min(goal.last, now)]
    used = {r.item.day for r in shifts}
    dates = sorted(d for d in schedule if max(now, goal.first) <= d <= goal.last
                   and d not in used and (not goal.checked or not goal.confirmed or d > goal.checked))
    n = len(dates)
    # Итог Яндекс Про охватывает цель целиком. Смены не увеличивают его.
    relevant = [] if manual else shifts
    known = [r.item.goal_count if offer else r.result for r in relevant]
    done = goal.confirmed if manual else sum(x for x in known if x is not None)
    unconfirmed = offer and not manual and not any(x is not None for x in known)
    target = goal.target if offer else goal.amount
    left = max(0, target - done)
    per = None
    if n and left and not unconfirmed:
        per = ceil(D(left) / n) if offer else (left / n).quantize(D(".01"), rounding=ROUND_CEILING)
    allocation = []
    if offer and n and left and not unconfirmed:
        base, extra = divmod(left, n)
        allocation = [(day, base + int(i < extra)) for i, day in enumerate(dates)]
    # Не переносим разовые бонусы в будущую выручку.
    unknown_bonus = not offer and any(
        r.minutes and r.result is not None and r.without is None and r.item.day >= now - timedelta(days=89)
        for r in rows)
    sample = []
    for r in ([] if manual or unconfirmed else rows):
        if now - timedelta(days=89) <= r.item.day <= now and r.minutes:
            value = r.item.goal_count if offer else (r.without if r.without is not None else r.result)
            if value is not None:
                sample.append((value, r.minutes))
    count = len(sample)
    volume = sum(x for x, _ in sample)
    minutes = sum(t for _, t in sample)
    if manual:
        # Один выход в день. Не добавляем заказы и не относим весь счётчик
        # к последней смене. Неполное время не даёт почасового темпа.
        measured = [r for r in shifts if goal.checked and r.item.day <= goal.checked]
        count = len({r.item.day for r in measured})
        volume = done if count else 0
        minutes = sum(r.minutes for r in measured) if all(r.minutes for r in measured) else 0
    if unconfirmed:
        count = volume = minutes = 0
    duration = projection = None
    if count and n:
        projection = done + (volume * n // count if offer else ratio(volume * n, count))
        if minutes and volume > 0 and left:
            duration = ceil(D(left) * minutes / (volume * n))
    boundary = offer and any(
        r.item.day == goal.last and r.item.intervals and
        r.item.intervals[-1][1] < r.item.intervals[0][0] for r in relevant)
    available = max(0, (goal.last - max(now, goal.first)).days + 1 - n
                    - int(now in used or bool(goal.confirmed and goal.checked == now)))
    return dict(manual=manual, unconfirmed=unconfirmed, spare=available, unknown_bonus=unknown_bonus, allocation=allocation, boundary=boundary, goal=goal, offer=offer,
                target=target, done=done, left=left, dates=dates, n=n,
                per=per, missing=known.count(None), expired=now > goal.last, upcoming=goal.first > now,
                estimated=not offer and any(r.estimated for r in shifts),
                percent=max(0, min(100, int(D(done) * 100 / target))),
                rate=ratio(volume, minutes, 60), count=count, duration=duration, projection=projection,
                extra_days=max(0, ceil(D(left) * count / volume) - n) if volume > 0 else None,
                on_track=projection is not None and projection >= target)


def history_start(goals, now):
    return min(now - timedelta(days=89), min(g.first for g in goals))


def cards(goals, now, rows=None):
    if not goals:
        return []
    if rows is None:
        first = history_start(goals, now)
        rows = [calculate(s) for s in Shift.objects.filter(archived=False, day__range=(first, now))]
    schedule = {date.fromisoformat(d) for s in Schedule.objects.filter(
        month__range=(now.replace(day=1), max(g.last for g in goals))) for d in s.days}
    from collections import Counter
    counts = Counter((g.kind, g.first) for g in goals if not g.archived and g.kind != "offer")
    return [dict(progress(g, rows, schedule, now), duplicate=counts[g.kind, g.first] > 1)
            for g in goals]


def active_goals(now):
    return list(Goal.objects.filter(archived=False, last__gte=now))

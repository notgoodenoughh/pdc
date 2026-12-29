from datetime import timedelta
from django import template
from django.utils.html import format_html

from ..finance import calculate, summarize, total
from ..models import Shift
from ..progress import active_goals, cards, history_start

register = template.Library()


@register.filter
def kopecks(value):
    return "" if value is None else str(int(value * 100))


def period_summary(history, first, today):
    rows = [row for row in history if row.item.day >= first]
    complete = [row for row in rows if row.result is not None]
    totals = summarize(rows, [])
    # Итог на конец каждого дня. Черновики не входят ни в график, ни в сумму.
    daily = [0] * ((today - first).days + 1)
    for row in complete:
        daily[(row.item.day - first).days] += row.result
    values = [0]
    for amount in daily:
        values.append(values[-1] + amount)
    low, high = min(values), max(values)

    def y(value):
        return 84 - round((value - low) * 76 / (high - low)) if high != low else 46

    line = " ".join(f"{round(i * 320 / len(daily))},{y(value)}" for i, value in enumerate(values))
    return dict(first=first, s=totals, line=line, end=y(values[-1]), zero=y(0),
                net=total(*(row.net for row in complete)), costs=total(*(row.costs for row in complete)))


@register.inclusion_tag("delivery/summary.html")
def dashboard(today):
    month = today.replace(day=1)
    week = today - timedelta(days=today.weekday())
    history = Shift.objects.filter(archived=False, day__lte=today)
    goals = active_goals(today)
    first = history_start(goals, today) if goals else min(week, month)
    rows = [calculate(item) for item in history.filter(day__gte=first)]
    last = rows[0] if rows else None
    if not last:
        previous = history.first()
        if previous:
            last = calculate(previous)
    # Ближайшая действующая цель с остатком важнее будущих и уже выполненных.
    active = cards(goals, today, rows=rows)
    active.sort(key=lambda c: (c["duplicate"], not c["left"], c["upcoming"]))
    draft = next((r.item for r in rows if r.item.day >= min(month, week) and r.result is None), None)
    return dict(cards=active, today=today, last=last, draft=draft,
                month=period_summary(rows, month, today), week=period_summary(rows, week, today))


@register.filter
def num(value, places=2):
    if value is None:
        return "—"
    if places == 6:
        return f"{value:.6f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{value:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")


@register.filter
def rub(value):
    return format_html('<span class="money">{} ₽</span>', num(value)) if value is not None else "—"


@register.filter
def clock(value):
    return f"{value // 60} ч {value % 60:02} мин" if value is not None else "—"

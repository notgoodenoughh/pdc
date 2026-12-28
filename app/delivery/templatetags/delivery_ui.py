from django import template
from django.utils.html import format_html

from ..finance import calculate, summarize, total
from ..models import Shift
from ..progress import active_cards

register = template.Library()


@register.inclusion_tag("delivery/summary.html")
def dashboard(today):
    first = today.replace(day=1)
    history = Shift.objects.filter(archived=False, day__lte=today)
    rows = [calculate(item) for item in history.filter(day__gte=first)]
    complete = [row for row in rows if row.result is not None]
    last = rows[0] if rows else None
    if not last:
        previous = history.first()
        if previous:
            last = calculate(previous)
    return {
        "cards": active_cards(today), "today": today, "first": first, "last": last, "s": summarize(rows, []),
        "net": total(*(row.net for row in complete)),
        "costs": total(*(row.costs for row in complete)),
    }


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

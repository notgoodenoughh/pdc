from django import template
from django.utils.html import format_html

register = template.Library()


@register.filter
def kopecks(value):
    return "" if value is None else str(int(value * 100))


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

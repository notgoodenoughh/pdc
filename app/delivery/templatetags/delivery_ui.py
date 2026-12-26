from django import template

register = template.Library()


@register.filter
def num(value, places=2):
    if value is None:
        return "—"
    if places == 6:
        return f"{value:.6f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{value:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")


@register.filter
def rub(value):
    return num(value) + " ₽" if value is not None else "—"


@register.filter
def clock(value):
    return f"{value // 60} ч {value % 60:02} мин" if value is not None else "—"

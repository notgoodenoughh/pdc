from calendar import monthrange
from datetime import date, timedelta
from core.dates import today


def bounds(query):
    if query.get("period") == "custom":
        first = date.fromisoformat(query.get("from", ""))
        last = date.fromisoformat(query.get("to", ""))
        if last < first:
            raise ValueError
        return first, last
    day = date.fromisoformat(query["on"]) if query.get("on") else today()
    kind = query.get("period", "month")
    if kind == "day":
        return day, day
    if kind == "week":
        first = day - timedelta(days=day.weekday())
        return first, first + timedelta(days=6)
    if kind == "month":
        return day.replace(day=1), day.replace(day=monthrange(day.year, day.month)[1])
    if kind == "all":
        return date.min, date.max
    raise ValueError


def interval_minutes(pairs):
    """Пары идут по времени, начиная с первого заказа. Одна смена занимает до суток."""
    def value(clock):
        hour, minute = map(int, clock.split(":"))
        return hour * 60 + minute

    first = value(pairs[0][0])
    previous = total = 0
    for start, end in pairs:
        begin = (value(start) - first) % 1440
        length = (value(end) - value(start)) % 1440
        if begin < previous or begin + length > 1440:
            raise ValueError("Проверьте порядок и пересечения. От начала до конца смены должно пройти не более суток.")
        previous = begin + length
        total += length
    return total


def duration(start, end, minutes):
    if minutes is not None:
        return minutes
    if start is None or end is None:
        return None
    return ((end.hour - start.hour) * 60 + end.minute - start.minute) % 1440


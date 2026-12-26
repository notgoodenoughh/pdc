from calendar import monthrange
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone
from core.models import Workspace


def today():
    workspace = Workspace.objects.filter(pk=1).first()
    return timezone.localdate(timezone=ZoneInfo(workspace.zone if workspace else "Europe/Moscow"))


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


def duration(start, end, minutes):
    if minutes is not None:
        return minutes
    if start is None or end is None:
        return None
    return ((end.hour - start.hour) * 60 + end.minute - start.minute) % 1440


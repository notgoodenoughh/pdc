from zoneinfo import ZoneInfo
from django.utils import timezone
from .models import Workspace


def zone():
    return ZoneInfo(Workspace.objects.filter(pk=1).values_list("zone", flat=True).first() or "Europe/Moscow")


def today():
    return timezone.localdate(timezone=zone())

from .models import Schedule, Shift


def summary(day):
    planned = Schedule.objects.filter(month=day.replace(day=1)).values_list("days", flat=True).first()
    return dict(outing=day.isoformat() in (planned or [])
                and not Shift.objects.filter(day=day, archived=False).exists())

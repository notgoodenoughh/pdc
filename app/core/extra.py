import shutil
from pathlib import Path
from django.conf import settings
from django.shortcuts import render
from django.http import JsonResponse
from core.dates import zone
from django.utils import timezone
from core.backup_status import backup_status
from desk.models import Task, Memo
from garage.models import Car, Entry


def read_value(name, converter=str):
    try:
        return converter(Path(name).read_text().strip())
    except (OSError, ValueError, IndexError):
        return None


def pulse():
    vault = backup_status(timezone.now(), "UTC")
    if vault and vault["warning"]:
        return {"state": "warn", "text": vault["warning"]}
    if shutil.disk_usage(settings.DATA).free < 1024**3:
        return {"state": "warn", "text": "Свободно меньше 1 ГиБ"}
    return {"state": "ok", "text": "Сервер отвечает"}


def system(request):
    if request.GET.get("pulse") == "1":
        return JsonResponse(pulse())
    thermal = "/sys/class/thermal/thermal_zone81/"
    battery = "/sys/class/power_supply/battery/"
    temp = None
    if read_value(thermal + "type") == "battery":
        temp = read_value(thermal + "temp", lambda x: int(x)/1000)
    power = {"Charging": "Заряжается", "Discharging": "Разряжается", "Full": "Заряжен",
             "Not charging": "Не заряжается"}.get(read_value(battery+"status"))
    return render(request, "system.html", dict(
        host="POCO" if hasattr(settings, "VAULT_STATE") else "Локальная версия",
        free=round(shutil.disk_usage(settings.DATA).free / 1024**3, 1),
        uptime=read_value("/proc/uptime", lambda x: int(float(x.split()[0])//3600)),
        temp=temp, charge=read_value(battery+"capacity", int), power=power,
        vault=backup_status(timezone.now(), zone().key)))


def export(request):
    def rows(model):
        return list(model.objects.values(*(f.attname for f in model._meta.fields if f.name != "token")))
    response = JsonResponse(dict(version=1, car=rows(Car),
        events=rows(Entry), tasks=rows(Task),
        inbox=list(Memo.objects.values("id", "text", "filename", "processed", "created", "updated"))),
        json_dumps_params={"ensure_ascii": False, "indent": 2})
    response["Content-Disposition"] = 'attachment; filename="organizer.json"'
    return response

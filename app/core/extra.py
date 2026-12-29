import shutil
from pathlib import Path
from django.conf import settings
from django.shortcuts import render
from django.http import JsonResponse
from core.dates import zone
from django.utils import timezone
from core.backup_status import backup_status, certificate_status
from desk.models import Task, Memo
from garage.models import Car, Entry


def read_value(name, converter=str):
    try:
        return converter(Path(name).read_text().strip())
    except (OSError, ValueError, IndexError):
        return None


def pulse():
    now = timezone.now()
    vault = backup_status(now, "UTC")
    warnings, operations = [], []
    if vault and vault["warning"]:
        warnings.append(vault["warning"])
    if shutil.disk_usage(settings.DATA).free < 1024**3:
        warnings.append("Свободно меньше 1 ГиБ")
    auto = getattr(settings, "VAULT_STATE", None)
    if auto:
        cert = certificate_status(now, 'UTC')
        if cert and cert['warning']:
            warnings.append(cert['warning'])
        for path, limit, label in (
            (auto.parent / "update.running", 1200, "Обновление PDC"),
            (auto / "copy.running", 10800, "Автокопирование"),
        ):
            try:
                age = now.timestamp() - path.stat().st_mtime
            except FileNotFoundError:
                continue
            except OSError:
                warnings.append("Нет доступа к статусу операции")
                continue
            if 0 <= age < limit:
                operations.append(label)
            else:
                warnings.append(label + " · завершение не подтверждено")
    return {"state": "warn" if warnings else "busy" if operations else "ok",
            "text": " · ".join(warnings + operations) or "Сервер отвечает",
            "checked": timezone.localtime(now, timezone.get_default_timezone()).strftime("%H:%M:%S"),
            "running": bool(operations)}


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
        cert=certificate_status(timezone.now(), zone().key),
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

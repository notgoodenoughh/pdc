"""Читаем только локальную отметку подтверждённой отправки pdc-vault."""
import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from django.conf import settings


def backup_status(now, zone):
    folder = getattr(settings, "VAULT_STATE", None)
    if folder is None:
        return None
    try:
        state = json.loads((folder / "success.json").read_bytes())
        if not isinstance(state, dict) or not re.fullmatch(
                r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{64}\.age", state["name"]
        ) or not re.fullmatch(r"[a-f0-9]{64}", state["sha256"]):
            raise ValueError
        stamp = datetime.strptime(state["name"][:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        age = now - stamp
        if age < timedelta(0):
            raise ValueError
        if age >= timedelta(hours=25):
            warning = "Автокопия просрочена"
        elif (folder / "last-error").is_file():
            warning = "Ошибка отправки автокопии"
        else:
            warning = ""
        return {"warning": warning, "date": stamp.astimezone(ZoneInfo(zone)).strftime("%d.%m.%Y в %H:%M")}
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        return {"warning": "Автокопия не подтверждена", "date": None}

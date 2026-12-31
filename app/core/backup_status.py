"""Читаем только локальную отметку подтверждённой отправки pdc-vault."""
import json
import re
import ssl
import subprocess
from functools import lru_cache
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
        if age >= timedelta(hours=13):
            warning = "Автокопия просрочена"
        elif (folder / "last-error").is_file():
            warning = "Ошибка отправки автокопии"
        else:
            warning = ""
        status = {"warning": warning, "date": display(stamp, zone)}
        if type(state.get("snapshot_bytes")) is int and state["snapshot_bytes"] > 0:
            status["snapshot_bytes"] = state["snapshot_bytes"]
        try:
            sent = datetime.fromisoformat(state["verified_at"])
            if stamp <= sent <= now:
                status["sent"] = display(sent, zone)
        except (KeyError, ValueError, TypeError, OverflowError):
            pass
        if type(state.get("bytes")) is int and state["bytes"] >= 0:
            status["bytes"] = state["bytes"]
            if type(state.get("change")) is int:
                status["change"] = state["change"]
        for stage in ("inventory", "restored"):
            status[stage] = verification(folder / (stage + ".json"), now, zone, state)
        return status
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        return {"warning": "Автокопия не подтверждена", "date": None}


def display(value, zone):
    return value.astimezone(ZoneInfo(zone)).strftime("%d.%m.%Y в %H:%M")


def verification(path, now, zone, state):
    try:
        data = json.loads(path.read_bytes())
        stamp = datetime.strptime(data["name"][:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        checked = datetime.fromisoformat(data["checked"])
        if (not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{64}\.age", data["name"])
                or not re.fullmatch(r"[a-f0-9]{64}", data["sha256"])
                or type(data["objects"]) is not int or data["objects"] < 0
                or not stamp <= checked <= now):
            return None
        return dict(date=display(checked, zone), snapshot=display(stamp, zone), objects=data["objects"],
                    current=all(data[k] == state[k] for k in ("name", "sha256")))
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        return None


@lru_cache(maxsize=4)
def expiry(path, mtime):
    result = subprocess.check_output(["openssl", "x509", "-in", str(path), "-noout", "-enddate"],
                                     stderr=subprocess.DEVNULL, timeout=2).decode("ascii").strip()
    return datetime.fromtimestamp(ssl.cert_time_to_seconds(result.split("=", 1)[1]), timezone.utc)


def certificate_status(now, zone):
    folder = getattr(settings, "VAULT_STATE", None)
    if not folder:
        return None
    acme = folder.parent / "acme"
    if not settings.SECURE_SSL_REDIRECT and not acme.is_dir():
        return None
    result, warnings = {}, []
    try:
        path = (acme / "live/fullchain.pem").resolve(strict=True)
        end = expiry(path, path.stat().st_mtime_ns)
        result["end"] = display(end, zone)
        if end <= now:
            warnings.append("Срок HTTPS истёк")
        elif end - now <= timedelta(days=14):
            warnings.append("Истекает срок HTTPS")
    except (OSError, ValueError, IndexError, OverflowError, subprocess.SubprocessError):
        warnings.append("Срок HTTPS неизвестен")
    try:
        last = datetime.fromtimestamp((acme / "last-success").stat().st_mtime, timezone.utc)
        result["last"] = display(last, zone)
        if not timedelta() <= now - last < timedelta(hours=36):
            warnings.append("Проверьте продление HTTPS")
    except (OSError, ValueError, OverflowError):
        warnings.append("Нет отметки продления HTTPS")
    return dict(result, warning=" · ".join(warnings))

"""Локальные показания. Никаких запросов к внешним системам."""
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess

from .modules import enabled

SERVICES = {"web":"Приложение", "gateway":"HTTPS", "vault":"Копирование",
            "renew":"Продление HTTPS", "sshd":"SSH", "bot":"Telegram"}


def services(folder, now):
    if not folder:
        return []
    sv = shutil.which("sv")
    base = Path(os.environ.get("PREFIX", "/data/data/com.termux/files/usr")) / "var/service"
    paths = [str(base / ("pdc-" + key)) for key in SERVICES]
    lines = []
    if sv:
        try:
            result = subprocess.run([sv, "status", *paths], capture_output=True, timeout=2, text=True)
            lines = result.stdout.splitlines()
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    states = []
    for (key, label), path in zip(SERVICES.items(), paths):
        line = next((s for s in lines if s.startswith(("run: "+path+":", "down: "+path+":"))), "")
        status, text = ("ok", "Работает") if line.startswith("run:") else (
            ("down", "Остановлена") if line else ("warn", "Нет данных"))
        if key == "bot" and status == "ok":
            if not enabled("desk"):
                status, text = "idle", "Дела отключены"
            else:
                status, text = "warn", "Связь не подтверждена"
                try:
                    info = json.loads((folder.parent / "bot/status.json").read_bytes())
                    if 0 <= now.timestamp() - info["at"] < 1000:
                        if info["status"] in ("ready", "connected") and now.timestamp()-info["at"] <= 120:
                            status, text = "ok", "На связи" if info["status"]=="connected" else "Готов к привязке"
                        elif info["status"] in ("OSError", "TimeoutError", "network"):
                            text = "Нет связи с API"
                except (OSError, ValueError, KeyError, TypeError):
                    pass
        states.append((label, status, text))
    return states


def power_history(folder, now, zone):
    if not folder:
        return None
    try:
        samples = json.loads((folder / "power-week.json").read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(samples, list):
        return None
    buckets = {}
    recent = []
    for row in samples[-2016:]:
        if not isinstance(row, list) or len(row) != 3:
            continue
        stamp, level, temp = row
        if (type(stamp) is not int or not 0 <= now.timestamp()-stamp < 604800 or
                type(level) is not int or not 0 <= level <= 100):
            continue
        if type(temp) not in (int, float) or not -50 <= temp <= 100:
            temp = None
        dt = datetime.fromtimestamp(stamp, zone)
        recent.append((dt, level, temp))
        label = dt.strftime("%d.%m %H:00") if now.timestamp()-stamp < 86400 else dt.strftime("%d.%m")
        levels, temps = buckets.setdefault(label, ([], []))
        levels.append(level)
        if temp is not None:
            temps.append(temp)
    if not recent:
        return None

    def span(values):
        if not values:
            return "—"
        low, high = min(values), max(values)
        return (str(low) if low == high else f"{low}–{high}").replace(".", ",")

    dt, _, temp = recent[-1]
    fresh = now.timestamp()-dt.timestamp() < 900
    return dict(last=dt.strftime("%d.%m %H:%M"), fresh=fresh, temperature=temp if fresh else None,
                rows=[(label, span(levels), span(temps)) for label, (levels,temps) in reversed(buckets.items())],
                samples=recent[-12:][::-1])

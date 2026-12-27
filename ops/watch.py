"""Внешний наблюдатель на ПК, без доступа к паролю владельца."""
import argparse
import csv
import time
from datetime import datetime, timezone
from pathlib import Path
from control import ROOT, URL, backup, client, run

PERIOD = 300
LENGTH = 72 * 3600
REPORT = ROOT / "watch.csv"


def sample():
    ok, temp, available, uptime, web = 0, "", "", "", ""
    try:
        with client(True).open(URL + "/", timeout=8) as response:
            ok = int("/login/" in response.url and b'name="password"' in response.read())
    except Exception:
        pass
    try:
        raw = run("""z=/sys/class/thermal/thermal_zone81
test "$(cat "$z/type")" = battery && cat "$z/temp" || echo NA
awk '/^MemAvailable:/{print $2}' /proc/meminfo
uptime -p || echo NA
if test -d "$PREFIX/var/service/pdc-web"; then sv status "$PREFIX/var/service/pdc-web" | cut -d' ' -f1; else echo absent; fi""", timeout=15)
        value, available, uptime, web = raw.decode().strip().splitlines()
        if value.isdigit():
            temp = int(value) / 1000
    except Exception:
        pass
    return ok, temp, available, uptime, web


def record():
    # Каждый запуск независим. Сон или перезапуск ПК остаются видимыми пропусками.
    now = datetime.now(timezone.utc)
    values = sample()
    with REPORT.open("a", encoding="ascii", newline="") as out:
        writer = csv.writer(out)
        if not out.tell():
            writer.writerow(["epoch", "utc", "https", "battery_C", "available_KiB", "uptime", "web"])
        writer.writerow([int(now.timestamp()), now.isoformat(), *values])
    if not values[0]:
        raise SystemExit(1)


def report():
    with REPORT.open(encoding="ascii") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit("Нет измерений")
    stamps = [int(r["epoch"]) for r in rows]
    temps = [float(r["battery_C"]) for r in rows if r["battery_C"]]
    gaps = [b-a for a, b in zip(stamps, stamps[1:])]
    print("Часов между крайними замерами:", round((stamps[-1]-stamps[0])/3600, 3))
    print("Замеров:", len(rows), "ошибок HTTPS:", sum(r["https"] != "1" for r in rows))
    print("Максимальный интервал, с:", max(gaps, default=0), "интервалов >330 с:", sum(g>330 for g in gaps))
    print("Максимум датчика батареи, °C:", max(temps, default=None), "без показаний:", len(rows)-len(temps))
    print("Проверить пропуски и условия по журналу. Итог приёмки автоматически не присваивается.")


def watch():
    with REPORT.open("x", encoding="ascii", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["epoch", "utc", "https", "battery_C", "available_KiB", "uptime", "web"])
        start = int(time.time())
        for step in range(LENGTH // PERIOD + 1):
            target = start + step * PERIOD
            if time.time() > target + PERIOD:
                continue
            time.sleep(max(0, target - time.time()))
            now = datetime.now(timezone.utc)
            writer.writerow([int(now.timestamp()), now.isoformat(), *sample()])
            stream.flush()


def daily():
    # Повторный запуск в течение суток нужен только при сбое предыдущей проверки.
    latest = max((p.stat().st_mtime for p in (ROOT / "backups").glob("*.sha256")), default=0)
    if time.time() - latest >= 86400:
        backup()
    from vault import sync
    sync()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["once", "watch", "report", "daily", "tail-watch", "tail-report", "record"])
    parser.add_argument("--series", type=int)
    args = parser.parse_args()
    if args.series is not None:
        if args.action not in ("record", "report"):
            parser.error("--series: record / report")
        REPORT = ROOT / f"watch-{args.series}.csv"
    if args.action == "record":
        if args.series is None:
            parser.error("record: --series")
        record()
        raise SystemExit(0)
    if args.action.startswith("tail-"):
        REPORT = ROOT / "watch-extension.csv"
        LENGTH = 2 * 3600
        args.action = args.action[5:]
    if args.action == "once":
        print(sample())
    else:
        {"watch": watch, "report": report, "daily": daily}[args.action]()

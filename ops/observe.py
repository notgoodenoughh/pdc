"""Временное наблюдение за локальным сокетом. Не проверяет внешний маршрут."""
import os
import socket
import time
from pathlib import Path
from datetime import datetime, timezone

root = Path.home() / "pdc"
log = root / "observations.csv"
end = int((root / "observe-until").read_text())
while time.time() <= end:
    start = time.time()
    status = 0
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(8)
            conn.connect(str(root / "app.sock"))
            conn.sendall(b"GET /login/ HTTP/1.1\r\nHost: 192.168.1.10:8443\r\nConnection: close\r\n\r\n")
            status = int(conn.recv(512).split()[1])
    except (OSError, ValueError, IndexError):
        pass
    value = ""
    try:
        zone = Path("/sys/class/thermal/thermal_zone81")
        if (zone / "type").read_text().strip() == "battery":
            value = int((zone / "temp").read_text()) / 1000
    except (OSError, ValueError):
        pass
    with log.open("a") as out:
        print(datetime.fromtimestamp(start, timezone.utc).isoformat(), status, value, sep=",", file=out)
    time.sleep(max(1, start + 300 - time.time()))
Path("down").touch()
os.execlp("sv", "sv", "down", str(Path.cwd()))

"""Однократное подключение GitHub Releases к Termux и задача runit."""
import getpass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone


def enable():
    from control import run, pack
    if not sys.stdin.isatty():
        raise SystemExit("Требуется интерактивная консоль")
    token = getpass.getpass("GitHub fine-grained token только для pdc-vault: ").strip()
    if token.count("github_pat_") != 1 or not token.startswith("github_pat_") or not token.isascii():
        raise SystemExit("Вставьте ровно один fine-grained token.")
    from vault import API
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
    req = Request(API)
    req.add_unredirected_header("Authorization", "Bearer " + token)
    try:
        with urlopen(req, timeout=15) as result:
            repo = json.load(result)
        if not repo["private"] or repo["id"] != 1512842057:
            raise SystemExit("Не подтверждён приватный репозиторий.")
    except HTTPError as error:
        raise SystemExit(f"GitHub HTTP {error.code}. Проверьте токен и доступ к pdc-vault.") from None
    archive = pack([(Path("ops") / name, name) for name in ("autonomous.py", "vault.py")])
    run("set -eu; umask 077; cd pdc; mkdir -p auto; cd auto; tar xf -", archive)
    run("set -eu; umask 077; cd pdc; cat > vault.new; mv vault.new vault.token", token.encode())
    print(run("python -B pdc/auto/autonomous.py once").decode())
    install_service()


def install_service():
    from control import run
    run("""set -eu
umask 077
cd pdc
if [ ! -e "$PREFIX/var/service/pdc-vault" ]; then
    mkdir vault-service
    cat > vault-service/run
    chmod 700 vault-service/run
    mv vault-service "$PREFIX/var/service/pdc-vault"
fi""", b'#!/data/data/com.termux/files/usr/bin/sh\numask 077\nexec python -B "$HOME/pdc/auto/autonomous.py" loop\n')


def sample_power(auto):
    # Не задерживаем снимок из-за недоступного плагина Android.
    import shutil
    command = shutil.which("termux-battery-status")
    if not command:
        return
    try:
        # Завершаем всю группу, включая процесс termux-api внутри shell-обёртки.
        raw = subprocess.check_output(["timeout", "-k", "1", "4", command],
                                      timeout=8, stderr=subprocess.DEVNULL)
        obj = json.loads(raw)
        level = obj["percentage"]
        status = obj["status"].replace("_", " ").capitalize()
        if type(level) is int and 0 <= level <= 100:
            temperature = obj.get("temperature")
            if type(temperature) not in (int, float) or not -50 <= temperature <= 100:
                temperature = None
            temp = auto / "battery.tmp"
            temp.write_text(json.dumps(dict(level=level, status=status, temperature=temperature)))
            temp.replace(auto / "battery.json")
            now = int(time.time())
            path = auto / "power-week.json"
            try:
                rows = json.loads(path.read_bytes())
                rows = [r for r in rows if isinstance(r, list) and len(r) == 3
                        and isinstance(r[0], int) and now-604800 < r[0] < now]
            except (OSError, ValueError, TypeError):
                rows = []
            rows.append([now, level, temperature])
            temp.write_text(json.dumps(rows[-2016:], separators=(",", ":")))
            temp.replace(path)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        pass


def once(force=False):
    import fcntl
    root = Path.home() / "pdc"
    with (root / "auto" / "transfer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if force:
                raise RuntimeError("Уже идёт копирование")
            return
        run_copy(root, force)


def run_copy(root, force):
    auto = root / "auto"
    current = (root / "current").resolve(strict=True)
    state = auto / "success.json"
    if not force and state.exists() and 0 <= time.time()-state.stat().st_mtime < 12 * 3600:
        return
    marker = auto / "copy.running"
    try:
        marker.touch()
    except OSError:
        # Индикация не должна мешать выполнению копии.
        marker = None
    try:
        transfer(auto, current, state)
    finally:
        if marker is not None:
            try:
                marker.unlink(missing_ok=True)
            except OSError:
                pass


def transfer(auto, current, state):
    from vault import send
    pending = next(auto.glob("*.age"), None)
    if pending is None:
        data = subprocess.check_output([sys.executable, "-B", current / "ops/snapshot.py", "--external"],
                                       timeout=7200)
        pending = auto / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + current.name + ".age")
        tmp = auto / "new.partial"
        tmp.write_bytes(data)
        tmp.rename(pending)
    data = pending.read_bytes()
    downloaded, link = send(pending.name, data)
    if downloaded != data:
        raise ValueError("Копия не совпадает с отправленной")
    usage = {}
    try:
        folder = auto.parent / "data"
        usage["bytes"] = (folder / "pdc.sqlite3").stat().st_size + sum(
            f.stat().st_size for f in (folder / "objects").glob("*") if f.is_file())
        previous = json.loads(state.read_bytes())["bytes"]
        if type(previous) is int and previous >= 0:
            usage["change"] = usage["bytes"] - previous
    except (OSError, KeyError, ValueError, TypeError):
        pass  # Не прерывать отправку из-за недоступности статистики.
    tmp = auto / "state.tmp"
    tmp.write_text(json.dumps(dict(link=link, name=pending.name, sha256=hashlib.sha256(data).hexdigest(),
                                   verified_at=datetime.now(timezone.utc).isoformat(), snapshot_bytes=len(data), **usage)))
    tmp.replace(state)
    os.utime(state, (time.time(), pending.stat().st_mtime))
    pending.unlink()
    print(link)


if __name__ == "__main__":
    if os.name == "nt":
        enable()
    elif sys.argv[1:] in (["once"], ["--now"]):
        once(force=sys.argv[1] == "--now")
    else:
        while True:
            sample_power(Path.home() / "pdc/auto")
            try:
                once()
                error = Path.home() / "pdc/auto/last-error"
                if error.exists():
                    error.replace(error.with_name("previous-error"))
            except Exception as exc:
                (Path.home() / "pdc/auto/last-error").write_text(
                    datetime.now(timezone.utc).isoformat() + " " + type(exc).__name__ + " " + str(getattr(exc, "code", "")))
            time.sleep(300)

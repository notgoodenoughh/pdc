"""Служба POCO. Все изменения очереди делает один процесс runit."""
import http.client
import json
import os
import secrets
import sys
import time
from pathlib import Path

ROOT = Path.home() / "pdc"
BASE = ROOT / "bot"


def store(path, value):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as file:
        json.dump(value, file)
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(path)


def read(path):
    if not path.exists():
        return {}
    return json.loads(path.read_bytes())


class Failure(Exception):
    def __init__(self, status, delay=0):
        self.status = status
        self.delay = delay


def api(method, **params):
    token = (ROOT / "telegram.token").read_text().strip()
    conn = http.client.HTTPSConnection("api.telegram.org", timeout=40)
    try:
        conn.request("POST", "/bot" + token + "/" + method, json.dumps(params),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        data = json.loads(response.read(4_000_000))
        if response.status != 200 or not data.get("ok"):
            raise Failure("api-" + str(response.status), data.get("parameters", {}).get("retry_after", 0))
        return data["result"]
    finally:
        conn.close()


def download(file_id):
    import re
    from core.media_voice import MAX_BYTES
    info = api("getFile", file_id=file_id)
    path = info.get("file_path", "")
    if (info.get("file_size",0)>MAX_BYTES or ".." in path or
            not re.fullmatch(r"[a-zA-Z0-9_/-]+[.][a-zA-Z0-9]+",path)):
        raise ValueError
    token = (ROOT / "telegram.token").read_text().strip()
    conn = http.client.HTTPSConnection("api.telegram.org", timeout=20)
    try:
        conn.request("GET", "/file/bot"+token+"/"+path)
        response = conn.getresponse()
        if response.status != 200:
            raise Failure("media")
        data = response.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES:
            raise ValueError
        return data
    finally:
        conn.close()


def pair():
    if read(BASE / "state.json").get("owner"):
        print("Уже привязан. Замена через эту команду запрещена.")
        return
    status = read(BASE / "status.json")
    if status.get("status") != "ready" or time.time() - status["at"] > 120:
        print("Связь с Telegram пока не подтверждена. Повторите позже.")
        return
    code = secrets.token_urlsafe(20)
    store(BASE / "pair.json", dict(code=code, expires=time.time()+600))
    print("Отправьте в личный чат своего бота в течение 10 минут. Не пересылайте код другим.")
    print("/start " + code)


def handle(update, state, now):
    from core.modules import enabled
    if not enabled("desk"):
        return
    from desk.telegram import accept_text
    msg = update.get("message") or {}
    chat, sender = msg.get("chat", {}), msg.get("from", {})
    uid = sender.get("id")
    if (type(uid) is not int or uid <= 0 or sender.get("is_bot") is not False
            or chat.get("type") != "private" or uid != chat.get("id")
            or "via_bot" in msg or ("forward_origin" in msg and not state.get("owner"))):
        return
    text = msg.get("text", "")
    if not state.get("owner"):
        challenge = read(BASE / "pair.json")
        if (challenge.get("expires", 0) > now and text.isascii()
                and secrets.compare_digest(text, "/start " + challenge["code"])):
            state.update(owner=uid, bound=msg["message_id"])
            return "PDC подключён. Отправьте текст, чтобы сохранить его во входящих."
        return
    if uid != state["owner"] or msg.get("message_id", 0) <= state["bound"]:
        return
    if enabled("delivery"):
        from desk.voice import process
        reply = process(msg, state, now, download)
        if reply is not None:
            return reply
    elif state.pop("command", None) or any(key in msg for key in ("voice", "video_note", "audio")):
        return "Голосовые команды отключены."
    if not text or text.lstrip().startswith("/"):
        return "Принимаю обычный текст. Для файлов используйте PDC."
    if accept_text(update, uid):
        return "Сохранено во входящих."
    return "Запись не сохранена. Проверьте текст."


def remind(state, now):
    from core.modules import enabled
    if not enabled("desk"):
        return
    from core.dates import zone
    from core.backup_status import backup_status
    from desk.models import Task
    from desk.telegram import notification
    local = now.astimezone(zone())
    day = local.date().isoformat()
    if not 8 <= local.hour < 22 or state.get("sent") == day:
        return
    due = Task.objects.filter(completed__isnull=True, due__lte=local.date()).exists()
    warning = (backup_status(now, local.tzinfo.key) or {}).get("warning")
    text = notification(due, warning)
    if text:
        api("sendMessage", chat_id=state["owner"], text=text)
        state["sent"] = day
        store(BASE / "state.json", state)


def status(value):
    store(BASE / "status.json", {"status": value, "at": int(time.time())})


def cycle(state):
    from core.modules import enabled
    if not enabled("desk"):
        status("disabled")
        time.sleep(60)
        return
    from django.utils.timezone import now
    from django.db import close_old_connections
    close_old_connections()
    active = state.get("owner") or read(BASE / "pair.json").get("expires", 0) > time.time()
    if not active:
        api("getMe")
        if api("getWebhookInfo")["url"]:
            raise Failure("webhook", 600)
        status("ready")
        time.sleep(60)
        return
    offset = state.get("offset", 0) if time.time()-state.get("last", 0) < 6*86400 else 0
    if state.get("command",{}).get("received",time.time()) < time.time()-900:
        state.pop("command")
        store(BASE / "state.json",state)
    updates = api("getUpdates", offset=offset, allowed_updates=["message"], limit=5, timeout=25)
    for update in updates:
        if update["update_id"] < offset:
            continue
        reply = handle(update, state, time.time())
        state.update(offset=update["update_id"]+1, last=time.time())
        store(BASE / "state.json", state)
        if state.get("owner"):
            (BASE / "pair.json").unlink(missing_ok=True)
        if reply:
            sent = api("sendMessage", chat_id=state["owner"], text=reply)
            cmd = state.get("command")
            if cmd and "/cancel_"+cmd["nonce"] in reply:
                cmd["reply"] = sent["message_id"]
                store(BASE / "state.json", state)
    if state.get("owner"):
        remind(state, now())
        status("connected")
    else:
        status("ready")


def main():
    os.umask(0o077)
    if sys.argv[1:] == ["pair"]:
        pair()
        return
    os.environ["DJANGO_SETTINGS_MODULE"] = "core.poco"
    import django
    django.setup()
    delay = 15
    while True:
        try:
            cycle(read(BASE / "state.json"))
            delay = 15
        except Exception as exc:
            status(exc.status if isinstance(exc, Failure) else type(exc).__name__)
            time.sleep(max(delay, getattr(exc, "delay", 0)))
            delay = min(delay*2, 900)


if __name__ == "__main__":
    main()

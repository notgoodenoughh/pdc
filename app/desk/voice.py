"""Чат с уже привязанным владельцем. Не использовать как HTTP-обработчик."""
import re
import uuid
from datetime import datetime
from core import voice
from core.dates import zone
from core.media_voice import MAX_BYTES, transcribe


def media(msg):
    for kind in ("voice", "video_note", "audio"):
        if kind in msg:
            return kind, msg[kind]
    document = msg.get("document",{})
    if document.get("mime_type","").startswith("audio/"):
        return "audio", document
    return None, None


def process(msg, state, now, download):
    uid, mid = state["owner"], msg["message_id"]
    text = msg.get("text", "").strip()
    kind, item = media(msg)
    forwarded = "forward_origin" in msg or "forward_date" in msg
    if forwarded and not kind:
        return ""
    old = state.get("command", {})
    if old and not 0 <= now-old["received"] <= 900:
        state.pop("command", None)
        old = {}
    code = old.get("nonce")
    reply = msg.get("reply_to_message",{}).get("message_id")
    correction = bool(reply and reply == old.get("reply"))
    if text.startswith(("/ok_", "/cancel_")):
        if reply and not correction:
            return "Ответьте на последний черновик."
        if not code or text not in ("/ok_"+code, "/cancel_"+code):
            return "Черновик недоступен."
        if text == "/cancel_"+code:
            state.pop("command")
            return "Отменено."
        if voice.confirm(old,uid):
            state.pop("command")
            return "Смена сохранена."
        return "Проверьте черновик и список смен."
    if reply and not correction and (kind or old):
        return "Ответьте на последний черновик."
    if not kind and not correction and not text.startswith("/pdc "):
        return None
    if msg.get("date") and not -60 <= now-msg["date"] <= 86400:
        return "Сообщение устарело. Повторите команду."
    if mid <= state.get("input_id", 0):
        return ""
    state["input_id"] = mid
    if kind:
        if (item.get("file_size",0)>MAX_BYTES or item.get("duration",0)>60
                or not item.get("file_id")):
            return "Лимит записи — 60 секунд и 12 МБ."
        if now-state.get("media_at",0)<5:
            return "Подождите 5 секунд и повторите."
        state["media_at"] = now
        try:
            text = transcribe(download(item["file_id"]))["text"]
        except Exception:
            return "Не удалось получить или распознать аудио. Повторите или введите /pdc и текст."
    text = text.removeprefix("/pdc ").strip()
    if not correction and re.match(r"^(нет\b|исправь|поправка)", text, re.I):
        return "Для исправления ответьте на сообщение с черновиком."
    if correction and (old["ambiguities"] or old["action"] != "create_shift"):
        return "Отправьте полную команду заново через /pdc или голосом."
    ident = old["id"] if correction else uuid.uuid5(uuid.NAMESPACE_URL,f"pdc:input:{uid}:{mid}")
    day = datetime.fromtimestamp(msg.get("date",now),zone()).date()
    try:
        cmd = voice.draft(text,"telegram_"+(kind or "text"),uid,ident,day,
                          old["parameters"] if correction else None)
    except (ValueError, OverflowError):
        return "Проверьте текст команды и дату."
    if cmd["action"] == "stats":
        return text+"\n"+voice.summary(cmd)
    if cmd["action"] != "create_shift":
        return "Для сценария откройте «Голос» в PDC."
    code = cmd["nonce"] = uuid.uuid4().hex[:12]
    state["command"] = cmd
    result = text+"\n\nЧерновик\n"+voice.summary(cmd)
    if cmd["ambiguities"]:
        result += "\nПовторите полную команду."
    else:
        result += "\nДля правки ответьте текстом или голосом."
        if not cmd["missing_fields"]:
            result += "\nПодтвердить /ok_"+code
    return result+"\nОтменить /cancel_"+code

"""Локальная подготовка. Нет сетевого клиента, ключей и фонового запуска."""
from uuid import NAMESPACE_URL, uuid5
from .models import Memo


def accept_text(update, owner_id):
    """Только для будущего доверенного получателя обновлений, не HTTP-маршрут."""
    if type(owner_id) is not int or owner_id <= 0:
        return None
    msg = update.get("message", {})
    chat = msg.get("chat", {})
    sender = msg.get("from", {})
    ident = msg.get("message_id")
    text = msg.get("text", "")
    if (chat.get("type") != "private" or chat.get("id") != owner_id or
            sender.get("id") != owner_id or sender.get("is_bot") is not False or
            type(ident) is not int or ident <= 0 or not isinstance(text, str) or
            not text.strip() or len(text) > 16000):
        return None
    token = uuid5(NAMESPACE_URL, f"pdc:telegram:{owner_id}:{ident}")
    return Memo.objects.get_or_create(token=token, defaults={"text": text})[0]


def notification(has_due, backup_warning):
    parts = []
    if has_due:
        parts.append("Есть задачи на сегодня.")
    if backup_warning:
        parts.append("Проверьте резервное копирование.")
    return " ".join(parts)

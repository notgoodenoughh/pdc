"""Подсказка к форме, без записи в базу."""
import re
from datetime import date, timedelta

RELATIVE = {"сегодня": 0, "завтра": 1, "послезавтра": 2}
WEEK = ("понедельник", "вторник", "среду", "четверг", "пятницу", "субботу", "воскресенье")
TOKEN = re.compile(
    r"(?<![\w.,])(?:сегодня|завтра|послезавтра|через\s+\d{1,3}\s+(?:день|дня|дней)|"
    r"(?:в|во)\s+(?:" + "|".join(WEEK) + r")|\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})(?!\w)")


def suggest(text, created):
    text = text.casefold()
    matches = list(TOKEN.finditer(text))
    if len(matches) != 1 or re.search(r"\b(?:не|или|либо|вчера|отмена|перенос)\b", text):
        return None
    token = matches[0].group()
    try:
        if token in RELATIVE:
            return created + timedelta(days=RELATIVE[token])
        if token.startswith("через"):
            return created + timedelta(days=int(token.split()[1]))
        if token.startswith("в"):
            offset = (WEEK.index(token.split()[1]) - created.weekday()) % 7
            return created + timedelta(days=offset) if offset else None
        if "." in token:
            d, m, y = map(int, token.split("."))
            return date(y, m, d)
        return date.fromisoformat(token)
    except (ValueError, OverflowError):
        return None

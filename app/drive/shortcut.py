"""Приём одного файла из команды iOS. Доступ только на запись."""
import hashlib
import hmac
import json
import re
import secrets
import shutil
import tempfile
from uuid import uuid4
from pathlib import Path

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.db import DatabaseError, transaction
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from .views import CHUNK, LIMIT, RESERVE, receive


def state_path():
    return settings.DATA / "shortcut.json"


def store(data):
    with tempfile.NamedTemporaryFile(dir=settings.DATA, delete=False, mode="w") as out:
        json.dump(data, out)
    Path(out.name).replace(state_path())


def authorize(request):
    if not getattr(settings, "ENABLE_FILE_DROP", False):
        return None
    value = request.headers.get("X-PDC-Key", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", value):
        return None
    try:
        state = json.loads(state_path().read_text())
        if hmac.compare_digest(state["hash"], hashlib.sha256(value.encode()).hexdigest()):
            return state
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


@never_cache
@require_http_methods(["GET", "POST"])
def setup(request):
    if not getattr(settings, "ENABLE_FILE_DROP", False):
        return HttpResponse(status=404)
    secret = None
    if request.method == "POST":
        with transaction.atomic():
            if request.POST.get("action") == "disable":
                state_path().unlink(missing_ok=True)
                return redirect("files:shortcut")
            if request.POST.get("action") == "issue":
                secret = secrets.token_urlsafe(32)
                store({"hash": hashlib.sha256(secret.encode()).hexdigest()})
    return render(request, "drive/shortcut.html", dict(key=secret, active=state_path().exists()))


def reply(text, status=200):
    return HttpResponse(text, status=status, content_type="text/plain; charset=utf-8")


@login_not_required
def check_key(request):
    if not authorize(request):
        return reply("Ключ не действует", 403)
    if shutil.disk_usage(settings.DATA).free < RESERVE + 4 * LIMIT:
        return reply("Недостаточно места", 403)
    return reply("", 204)


@login_not_required
@csrf_exempt
@require_POST
def drop(request):
    # Ни cookie, ни вход владельца не подменяют ключ приёма.
    if not authorize(request):
        return reply("Ключ не действует", 403)
    if request.content_type != "multipart/form-data":
        return reply("Нужна форма с файлом", 400)
    file = request.FILES.get("file")
    if file is None or file.size > LIMIT:
        return reply("Отправьте один файл до 64 МиБ", 400)
    try:
        with transaction.atomic():
            state = authorize(request)
            if not state:
                return reply("Ключ отозван", 403)
            day = timezone.localdate().isoformat()
            if state.get("date") != day:
                state.update(date=day, count=0, size=0)
            if state["count"] >= 100 or state["size"] + file.size > 8 * LIMIT:
                return reply("Исчерпан дневной лимит команды", 429)
            state["size"] += file.size
            state["count"] += 1
            store(state)
            token = uuid4()
            for offset in range(0, file.size or 1, CHUNK):
                item = receive(token, file.name, None, file.size, offset, file.read(CHUNK))
            if not item:
                raise ValueError()
    except (ValueError, forms.ValidationError):
        return reply("Не сохранено. Проверьте имя, размер и свободное место.", 400)
    except (OSError, DatabaseError):
        return reply("Ошибка сохранения. Повторите позже.", 503)
    return reply("Сохранено в PDC", 201)

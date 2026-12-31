"""Шлюз текста. Аудио клиентов сюда не поступает."""
import logging
import uuid
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from .modules import enabled
from .dates import today

log = logging.getLogger("pdc.input")
MODULES = {}
if any(name == "delivery" for name, _, _ in settings.MODULES):
    from delivery import commands as delivery
    MODULES["delivery"] = delivery
VERSION = "c2e03f26"
ASSETS = {"tinyasr.wasm", "en-ru-uk.tzf.gz", "silero_vad.onnx.gz"}


def draft(text, source, owner, ident, day, previous=None):
    if not enabled("delivery") or not text.strip() or len(text) > 1200:
        raise ValueError
    # Ровно один зарегистрированный модуль. Другие команды не исполняются.
    module = "delivery"
    adapter = MODULES[module]
    action, params, missing, issues = adapter.parse(text, day, previous)
    cmd = dict(schema_version=1, id=str(uuid.UUID(str(ident))), source=source, owner=owner,
               received=int(timezone.now().timestamp()), module=module, action=action,
               parameters=params, missing_fields=missing, ambiguities=issues,
               requires_confirmation=action == "create_shift")
    adapter.prepare(cmd)
    log.info("draft %s %s %s", cmd["id"], source, action)
    return cmd


def summary(cmd):
    lines = [MODULES[cmd["module"]].describe(cmd), *cmd["ambiguities"]]
    for key in cmd["missing_fields"]:
        lines.append({"basis":"Уточните — до или после удержаний", "amount":"Укажите заработок",
                      "day":"Назовите дату смены"}[key])
    return "\n".join(filter(None,lines))


def confirm(cmd, owner):
    if (not enabled(cmd["module"]) or cmd["schema_version"] != 1 or cmd["owner"] != owner or
            not 0 <= timezone.now().timestamp()-cmd["received"] <= 900):
        return None
    result = MODULES[cmd["module"]].execute(cmd)
    log.info("confirm %s %s", cmd["id"], bool(result))
    return result


@require_GET
def page(request):
    return render(request, "voice.html", {"event":uuid.uuid4()})


@require_GET
def asset(request, version, name):
    if version != VERSION or name not in ASSETS | {"speech.js", "voice.js"}:
        raise Http404
    folder = settings.DATA / "speech" / VERSION if name in ASSETS else Path(__file__).parent
    try:
        stream = (folder/name).open("rb")
    except FileNotFoundError:
        raise Http404
    response = FileResponse(stream, content_type="text/javascript" if name.endswith(".js") else "application/octet-stream")
    response.static_ui = name in ASSETS
    return response


@require_POST
def command(request):
    def fail(msg, status=400):
        return JsonResponse({"error":msg},status=status)
    if request.content_type != "application/x-www-form-urlencoded" or len(request.body)>20000:
        return fail("Ожидается текст")
    key = "speech-"+str(request.user.pk)
    if not cache.add(key,1,60) and cache.incr(key)>35:
        return fail("Повторите через минуту",429)
    data = request.POST
    try:
        ident = str(uuid.UUID(data.get("event","")))
        op = data.get("op")
        old = request.session.get("input_draft",{})
        if op == "parse":
            cmd = draft(data.get("text",""), "pwa_voice" if data.get("voice")=="1" else "pwa_text",
                        request.user.pk,ident,today())
            cmd["nonce"] = uuid.uuid4().hex
            request.session["input_draft"] = cmd
            url = ""
            if cmd["action"] == "stats":
                url = "/delivery/?"+urlencode(cmd["parameters"])
            elif cmd["action"] == "scenario" and not cmd["ambiguities"]:
                url = "/delivery/plans/new/?draft="+cmd["nonce"]
            return JsonResponse(dict(summary=summary(cmd),nonce=cmd["nonce"],url=url,
                confirm=cmd["requires_confirmation"] and not cmd["ambiguities"] and not cmd["missing_fields"]))
        if (old.get("id") != ident or old.get("nonce") != data.get("nonce") or not old):
            return fail("Черновик изменился. Повторите разбор.",409)
        if op == "cancel":
            request.session.pop("input_draft")
            return JsonResponse({"cancelled":True})
        if op == "confirm":
            saved = confirm(old,request.user.pk)
            if saved:
                return JsonResponse({"saved":"/delivery/shift/"+str(saved.pk)+"/"})
            return fail("Проверьте черновик и список смен",409)
    except (ValueError, OverflowError):
        return fail("Проверьте текст, дату и числа")
    except DatabaseError:
        return fail("Сбой базы. Проверьте список смен.",503)
    return fail("Неизвестная команда")

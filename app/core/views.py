import csv
import sqlite3
from datetime import timedelta
from zoneinfo import ZoneInfo, available_timezones

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_not_required
from django.contrib.sessions.models import Session
from django.db import DatabaseError, transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST, require_http_methods

from storage import snapshot
from .backup_status import backup_status
from .models import LoginWindow, Workspace


def navigation(request):
    from .modules import active, locked, fingerprint
    from .assets import urls
    from .extra import pulse
    standard = not request.GET and request.path in (
        "/", "/files/", "/delivery/", "/delivery/goals/", "/delivery/plans/", "/delivery/parameters/")
    period = (request.path == "/delivery/" and set(request.GET) == {"period", "on"}
              and request.GET["period"] in ("day", "week", "month", "all"))
    calendar = request.path == "/delivery/goals/" and set(request.GET) == {"month"}
    quick = request.method == "GET" and (standard or period or calendar)
    enabled = active()
    capture = bool(enabled & {"desk", "delivery", "garage"})
    return {"module_key": fingerprint(enabled), "module_locked": locked(),
            "catalog": settings.MODULE_CATALOG, "enabled": enabled, "can_capture": capture, "can_add": capture or "drive" in enabled,
            "quick_tab": quick, "pulse": pulse, "ui": urls, "modules": [(reverse(prefix + ":home"), label)
                        for name, prefix, label in settings.MODULES if name in enabled]}


def reserve_attempt():
    now = timezone.now()
    with transaction.atomic():
        window, _ = LoginWindow.objects.get_or_create(pk=1, defaults={"start": now})
        if now >= window.start + timedelta(minutes=5):
            window.start, window.attempts = now, 0
        if window.attempts >= 5:
            return False
        window.attempts += 1
        window.save()
        return True


@login_not_required
@sensitive_post_parameters("password")
@never_cache
@require_http_methods(["GET", "POST"])
def signin(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        if not reserve_attempt():
            return render(request, "login.html", {"error": "Слишком много попыток. Повторите через 5 минут."}, status=429)
        user = authenticate(request, username="owner", password=request.POST.get("password", ""))
        if user is None:
            return render(request, "login.html", {"error": "Не удалось войти. Проверьте пароль."}, status=401)
        LoginWindow.objects.all().delete()
        login(request, user)
        return redirect("home")
    return render(request, "login.html")


@require_POST
def signout(request):
    if request.POST.get("all"):
        Session.objects.all().delete()
    logout(request)
    return redirect("login")


class NoteForm(forms.Form):
    note = forms.CharField(label="Блокнот", required=False, strip=False, max_length=5000,
                           widget=forms.Textarea(attrs={"placeholder": "Запишите важное…", "rows": 7}))
    revision = forms.IntegerField(widget=forms.HiddenInput)


class SettingsForm(forms.Form):
    title = forms.CharField(label="Название пространства", max_length=48)
    zone = forms.ChoiceField(label="Часовой пояс",
                             choices=[(z, z) for z in sorted(available_timezones())])
    revision = forms.IntegerField(widget=forms.HiddenInput)


def edit(request, form_class, page):
    obj, _ = Workspace.objects.get_or_create(pk=1)
    form = form_class(request.POST if request.method == "POST" else None, initial=vars(obj))
    status = 200
    if request.method == "POST" and form.is_valid():
        values = form.cleaned_data.copy()
        revision = values.pop("revision")
        try:
            changed = Workspace.objects.filter(pk=1, revision=revision).update(
                **values, updated=timezone.now(), revision=revision + 1)
        except DatabaseError:
            status = 503
            form.add_error(None, "Запись не удалась. Сохраните введённый текст и повторите позже.")
        else:
            if changed:
                messages.success(request, "Изменения сохранены")
                return redirect(page)
            obj.refresh_from_db()
            status = 409
            form.add_error(None, "Данные изменились в другой вкладке. Скопируйте свой вариант и обновите страницу.")
    attention = {}
    if page == "home":
        from .modules import dashboard
        day = timezone.localtime(timezone.now(), ZoneInfo(obj.zone)).date()
        attention = dashboard(day)
    return render(request, page + ".html", {
        **attention,
        "form": form, "space": obj, "conflict": status == 409,
        "today": timezone.localtime(timezone.now(), ZoneInfo(obj.zone)).date(),
        "vault": backup_status(timezone.now(), obj.zone) if page == "home" else None,
        "updated": timezone.localtime(obj.updated, ZoneInfo(obj.zone)).strftime("%d.%m.%Y · %H:%M"),
    }, status=status)


@require_http_methods(["GET", "POST"])
def workspace(request):
    return edit(request, NoteForm, "home")


@require_http_methods(["GET", "POST"])
def preferences(request):
    if request.method == "POST" and request.POST.get("action") == "modules":
        from .modules import save_selection, locked
        if locked():
            return HttpResponse("Состав задан окружением.", status=403)
        if request.POST.get("apply") != "1":
            return HttpResponse("Подтвердите изменения.", status=400)
        try:
            saved = save_selection(set(request.POST.getlist("module")), request.POST.get("previous"))
        except ValueError:
            return HttpResponse("Проверьте выбранные модули.", status=400)
        except (DatabaseError, OSError):
            return HttpResponse("Настройки не сохранены. Повторите позже.", status=503)
        if not saved:
            return HttpResponse("Состав изменился. Обновите настройки.", status=409)
        messages.success(request, "Состав модулей обновлён")
        return redirect("settings")
    return edit(request, SettingsForm, "settings")


def data(request):
    latest = max((settings.DATA / "backups").glob("pdc-*.sqlite3"), default=None)
    zone = Workspace.objects.filter(pk=1).values_list("zone", flat=True).first()
    return render(request, "data.html", {"latest": latest,
                                         "vault": backup_status(timezone.now(), zone or settings.TIME_ZONE)})


@require_POST
def backup(request):
    folder = settings.DATA / "backups"
    path = folder / timezone.now().strftime("pdc-%Y%m%d-%H%M%S-%f.sqlite3")
    pending = path.with_suffix(".partial")
    try:
        folder.mkdir(exist_ok=True, mode=0o700)
        digest = snapshot(settings.DATABASES["default"]["NAME"], pending)
        pending.rename(path)
    except (OSError, sqlite3.Error, ValueError):
        messages.error(request, "Копия не создана. Проверьте место и доступ к каталогу.")
    else:
        messages.success(request, "Копия проверена. SHA-256 " + digest)
    return redirect("data")


def export(request, kind):
    obj, _ = Workspace.objects.get_or_create(pk=1)
    fields = {"title": obj.title, "zone": obj.zone, "note": obj.note,
              "revision": obj.revision, "updated": obj.updated.isoformat()}
    if kind == "json":
        response = JsonResponse({"version": 1, "workspace": fields},
                                json_dumps_params={"ensure_ascii": False, "indent": 2})
    elif kind == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response.write("\ufeff")
        writer = csv.writer(response, delimiter=";", quoting=csv.QUOTE_ALL)
        writer.writerow(fields)
        for key in ("title", "note"):
            if fields[key].lstrip().startswith(("=", "+", "-", "@")):
                fields[key] = "'" + fields[key]
        writer.writerow(fields.values())
    else:
        raise Http404
    response["Content-Disposition"] = f'attachment; filename="pdc.{kind}"'
    return response

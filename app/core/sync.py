from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse, HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from pathlib import Path
from .records import persist
from django.utils.module_loading import import_string
from .modules import enabled

FORMS = {"task": "desk.forms.TaskForm", "memo": "desk.forms.MemoForm",
         "car-entry": "garage.forms.EntryForm", "shift": "delivery.forms.ShiftForm"}


@login_not_required
def asset(request, name):
    if name == "capture":
        return render(request, "capture.html")
    data = (Path(__file__).parent / name).read_bytes()
    if name == "sw.js":
        from .assets import urls
        from .modules import active, fingerprint
        import hashlib
        version = hashlib.sha256(fingerprint(active()).encode()).hexdigest()[:16]
        data = data.replace(b"__MODULES__", version.encode())
        icons = (Path(__file__).parent / "templates" / "icons.html").read_bytes()
        data = data.replace(b"__ICONS__", icons)
        data = data.replace(b"__CSS__", urls["css"].encode()).replace(b"__JS__", urls["js"].encode())
    return HttpResponse(data, content_type="text/javascript; charset=utf-8")


@require_http_methods(["GET", "POST"])
def sync(request):
    if request.method == "GET":
        return JsonResponse({"csrf": get_token(request)})
    kind = request.POST.get("capture_type")
    path = FORMS.get(kind)
    if path and not enabled(path.split(".")[0]):
        return JsonResponse({"error": "Модуль отключён. Запись осталась на устройстве."}, status=409)
    form_type = import_string(path) if path else None
    if not form_type:
        return JsonResponse({"error": "Проверьте вид записи."}, status=400)
    form = form_type(request.POST)
    if not form.is_valid():
        error = " ".join(
            str(form.fields[k].label or "") + " " + str(err) if k in form.fields else str(err)
            for k, errors in form.errors.items() for err in errors)
        return JsonResponse({"correct_day": kind == "shift" and "day" in form.errors,
                             "error": error}, status=422)
    obj = persist(form)
    if obj is None:
        return JsonResponse({"error": "Конфликт. Проверьте уже сохранённую запись."}, status=409)
    return JsonResponse({"saved": str(obj.token)})

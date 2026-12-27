from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse, HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from pathlib import Path
from .records import persist
from desk.forms import TaskForm, MemoForm
from garage.forms import EntryForm
from delivery.forms import ShiftForm


@login_not_required
def asset(request, name):
    if name == "capture":
        return render(request, "capture.html")
    return HttpResponse((Path(__file__).parent / name).read_bytes(), content_type="text/javascript; charset=utf-8")


@require_http_methods(["GET", "POST"])
def sync(request):
    if request.method == "GET":
        return JsonResponse({"csrf": get_token(request)})
    form_type = {"car-entry": EntryForm, "task": TaskForm, "memo": MemoForm, "shift": ShiftForm}.get(
        request.POST.get("capture_type"))
    if not form_type:
        return JsonResponse({"error": "Проверьте вид записи."}, status=400)
    form = form_type(request.POST)
    if not form.is_valid():
        return JsonResponse({"error": " ".join(
            str(form.fields[k].label or "") + " " + str(err) if k in form.fields else str(err)
            for k, errors in form.errors.items() for err in errors)}, status=422)
    obj = persist(form)
    if obj is None:
        return JsonResponse({"error": "Конфликт. Проверьте уже сохранённую запись."}, status=409)
    return JsonResponse({"saved": str(obj.token)})

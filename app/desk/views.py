import calendar
from datetime import timedelta
from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, FileResponse, JsonResponse
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST
from io import BytesIO

from core.dates import today
from core.records import edit_record
from .forms import MemoForm, TaskForm
from .models import Memo, Task


def home(request):
    done = request.GET.get("done") == "1"
    inbox = request.GET.get("inbox") == "1"
    memos = Paginator(Memo.objects.filter(processed=done).defer("content"), 12)
    tasks = Paginator(Task.objects.filter(completed__isnull=not done), 20)
    page = memos.get_page(request.GET.get("page"))
    validate = URLValidator(schemes=["https", "http"])
    for item in page:
        link = item.text.strip()
        if link.startswith(("https://", "http://")):
            try:
                validate(link)
            except ValidationError:
                continue
            item.link = link
    return render(request, "desk/home.html", dict(
        tasks=None if inbox else tasks.get_page(request.GET.get("tasks")),
        memos=page, inbox=inbox, done=done, today=today()))


def memo(request, pk=None):
    obj = get_object_or_404(Memo, pk=pk) if pk else None
    form = MemoForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=obj)
    return edit_record(request, form, "Входящие", "desk:home", "memo")


def download(request, pk):
    obj = get_object_or_404(Memo, pk=pk, content__isnull=False)
    return FileResponse(BytesIO(obj.content), as_attachment=True, filename=obj.filename,
                        content_type="application/octet-stream")


def task(request, pk=None):
    obj = get_object_or_404(Task, pk=pk) if pk else None
    if obj and obj.completed:
        return redirect("/desk/?done=1")
    source = None
    if not pk and request.GET.get("memo", "").isdigit() and len(request.GET["memo"]) <= 15:
        source = get_object_or_404(Memo.objects.defer("content"), pk=request.GET["memo"])
    initial = {"title": (source.text or source.filename)[:200]} if source else {}
    if source and request.method == "GET":
        from core.dates import zone
        from .deadline import suggest
        due = suggest(source.text, timezone.localdate(source.created, timezone=zone()))
        if due:
            initial["due"] = due
    form = TaskForm(request.POST if request.method == "POST" else None, instance=obj, initial=initial)
    if initial.get("due"):
        form.fields["due"].label = "Срок из записи · проверьте"
    if source:
        form.instance.source = source
    with transaction.atomic():
        response = edit_record(request, form, "Задача", "desk:home", "task")
        if source and response.status_code == 302:
            from django.db.models import F
            Memo.objects.filter(pk=source.pk, processed=False).update(processed=True, revision=F("revision")+1)
        return response


def next_due(obj):
    day = obj.due
    if obj.repeat in ("daily", "weekly"):
        return day + timedelta(days=1 if obj.repeat == "daily" else 7)
    year, month = divmod(day.year*12 + day.month-1 + (12 if obj.repeat == "yearly" else 1), 12)
    return day.replace(year=year, month=month+1,
                       day=min(obj.anchor or day.day, calendar.monthrange(year, month+1)[1]))


@require_POST
@transaction.atomic
def complete(request, pk):
    obj = get_object_or_404(Task, pk=pk)
    if not obj.completed:
        if str(obj.revision) != request.POST.get("revision"):
            return HttpResponse("Задача изменилась. Обновите список.", status=409)
        obj.completed = timezone.now()
        obj.revision += 1
        if obj.repeat:
            try:
                due = next_due(obj)
            except (OverflowError, ValueError):
                return HttpResponse("Проверьте срок повторения.", status=400)
            Task.objects.create(title=obj.title, repeat=obj.repeat, due=due,
                                anchor=obj.anchor, source_id=obj.source_id)
        obj.save()
        messages.success(request, "Выполнено. Назначен следующий срок." if obj.repeat else "Выполнено")
    return redirect("desk:home")


@require_POST
def process(request, pk):
    from django.db.models import F
    obj = get_object_or_404(Memo.objects.defer("content"), pk=pk)
    if str(obj.revision) != request.POST.get("revision") or not Memo.objects.filter(
            pk=pk, revision=obj.revision).update(processed=not obj.processed, revision=F("revision")+1):
        return HttpResponse("Запись изменилась. Обновите список.", status=409)
    if request.headers.get("Accept") == "application/json":
        return JsonResponse({"revision": obj.revision + 1, "processed": not obj.processed})
    return redirect("desk:home")

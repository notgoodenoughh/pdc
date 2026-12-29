import csv
from zoneinfo import ZoneInfo
from core.models import Workspace
from datetime import date, timedelta
from decimal import Decimal as D
from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from .finance import calculate, forecast, summarize, ratio, precise, less
from .forms import ShiftForm, DefaultsForm, ScenarioForm, PaymentForm, PARAMS
from .models import Shift, Defaults, Payment, Scenario, Goal, Schedule
from .periods import bounds, today
from .records import editor
from .insights import breakdown, thresholds
from .month_end import month_end


def url(name, *args):
    return reverse("delivery:" + name, args=args)


def parameters():
    obj, _ = Defaults.objects.get_or_create(pk=1, defaults={"tax_rate": D("8")})
    return obj


def preset():
    obj = parameters()
    return {key: getattr(obj, key) for key in PARAMS.split()}


def home(request):
    period = request.GET.get("period", "month")
    bad = False
    try:
        first, last = bounds(request.GET)
    except (ValueError, OverflowError):
        first, last = bounds({})
        period, bad = "month", True
    anchor = first if period == "custom" else request.GET.get("on") or today()
    if bad:
        anchor = today()
    archive_mode = request.GET.get("archive") == "1"
    if archive_mode:
        first, last, period = date.min, date.max, "all"
    now = today()
    filters = dict(day__range=(first, last if archive_mode else min(last, now)), archived=archive_mode)
    rows = [calculate(s) for s in Shift.objects.filter(**filters)]
    payments = list(Payment.objects.filter(**filters))
    previous = None
    through = min(last, now)
    days = (through - first).days + 1
    if not bad and period != "all" and 0 < days < first.toordinal():
        preceding = first - timedelta(days=days)
        until = first - timedelta(days=1)
        prior = Shift.objects.filter(day__range=(preceding, until), archived=False)
        previous = dict(first=preceding, last=until, days=days, through=through,
                        stats=summarize([calculate(s) for s in prior], []))
    return render(request, "delivery/home.html", {
        "previous": previous, "partial": not archive_mode and period != "all" and first <= now < last,
        "future_shifts": Shift.objects.filter(day__gt=now, archived=False).only("day"),
        "future_payments": Payment.objects.filter(day__gt=now, archived=False).only("day"),
        "analysis": breakdown(rows, now), "rows": rows, "payments": payments, "stats": summarize(rows, payments),
        "first": first, "last": last, "period": period, "bad_range": bad, "archive": archive_mode,
        "anchor": str(anchor), "periods": [("day", "День"), ("week", "Неделя"),
                                         ("month", "Месяц"), ("all", "Всё время")]})


def detail(request, pk):
    return render(request, "delivery/detail.html", {"r": calculate(get_object_or_404(Shift, pk=pk))})


@require_POST
def preview(request):
    from .templatetags.delivery_ui import num
    form = ShiftForm(request.POST)
    valid = form.is_valid()
    result = {"valid": valid}
    day = form.cleaned_data.get("day")
    if day:
        active = Shift.objects.filter(archived=False).exclude(token=form.cleaned_data.get("token"))
        result["count"] = active.filter(day=day).count()
        previous = active.filter(day__lt=day, start__isnull=False, end__isnull=False).first()
        if previous:
            result.update(previous=previous.intervals, previous_day=previous.day.strftime("%d.%m"))
        first = day - timedelta(days=day.weekday())
        last = first + timedelta(days=min(6, (date.max-first).days))
        days = {}
        for item in active.filter(day__range=(first, last)):
            days.setdefault(item.day.isoformat(), []).append({
                "amount": num(item.amount), "km": num(item.km), "orders": item.orders,
                "time": item.interval_text or (f"{item.minutes} мин" if item.minutes is not None else "—"),
                "edit": url("edit", item.pk)})
        result["days"] = days
    if valid:
        row = calculate(form.instance)
        result.update(balance=num(row.result), hourly=num(row.hourly), estimated=row.estimated)
    return JsonResponse(result)


def shift(request, pk=None):
    item = get_object_or_404(Shift, pk=pk) if pk else None
    initial = {}
    saved_on = None
    if not pk:
        params = parameters()
        initial = {key: getattr(params, key) for key in PARAMS.split()}
        try:
            initial["day"] = date.fromisoformat(request.GET.get("on", ""))
        except ValueError:
            initial["day"] = today()
        if params.revision and request.method == "GET":
            zone = Workspace.objects.filter(pk=1).values_list("zone", flat=True).first()
            saved_on = params.updated.astimezone(ZoneInfo(zone or "Europe/Moscow")).date()
    form = ShiftForm(request.POST if request.method == "POST" else None, instance=item, initial=initial)
    def destination(saved):
        if not pk and request.POST.get("next_day") == "1" and saved.day < date.max:
            suffix = "&week=1" if request.POST.get("week") == "1" else ""
            return url("new") + "?on=" + (saved.day + timedelta(days=1)).isoformat() + suffix
        return url("detail", saved.pk)

    return editor(request, form, "Изменить смену" if pk else "Записать смену",
                  destination, url("detail", pk) if pk else url("home"), quick=True,
                  saved_on=saved_on, current_day=today())


@transaction.atomic
def defaults(request):
    # Фоновая подготовка не создаёт запись. Первый POST сериализован с проверкой токена.
    # Версия 0 зарезервирована для автозаполнения без участия владельца.
    instance = Defaults.objects.filter(pk=1).first() or Defaults(tax_rate=D("8"), revision=1)
    form = DefaultsForm(request.POST if request.method == "POST" else None, instance=instance)
    return editor(request, form, "Параметры новых смен", lambda _: url("home"), url("home"),
                  intro="Прошлые смены и сценарии сохранят свои параметры.")


def payment(request, pk=None):
    obj = get_object_or_404(Payment, pk=pk) if pk else None
    form = PaymentForm(request.POST if request.method == "POST" else None, instance=obj,
                       initial={} if pk else {"day": today()})
    return editor(request, form, "Отдельный платёж",
                  lambda p: url("home") + "?period=month&on=" + p.day.isoformat(), url("home"),
                  intro="Не дублируйте расходы и удержания из смены.")


@require_POST
def archive(request, kind, pk):
    if kind not in ("shift", "payment"):
        raise Http404
    model = Shift if kind == "shift" else Payment
    with transaction.atomic():
        obj = get_object_or_404(model, pk=pk)
        if str(obj.revision) != request.POST.get("revision"):
            return HttpResponse("Запись изменилась. Обновите страницу.", status=409)
        obj.archived = not obj.archived
        obj.revision += 1
        obj.save()
    messages.success(request, "В архиве" if obj.archived else "Запись восстановлена")
    return redirect(url("home") + "?period=all")


def plans(request):
    rows = [forecast(p) for p in Scenario.objects.all()]
    for row in rows:
        row.thresholds = thresholds(row)
    baseline = next((r for r in rows if str(r.item.pk) == request.GET.get("base")), None)
    if baseline:
        for row in rows:
            row.delta = less(row.sum_result, baseline.sum_result)
    return render(request, "delivery/plans.html", {"rows": rows, "baseline": baseline, "month": month_end(today(), rows)})


@precise
def historical(coverage=None):
    rows = []
    skipped = {}
    for item in Shift.objects.filter(archived=False, day__lte=today()):
        row = calculate(item)
        reason = next((label for failed, label in (
            (item.basis != "net", "другая основа дохода"),
            (not row.minutes, "нет времени"), (row.km is None, "нет пробега"),
            (row.result is None, "неполные расходы или доход"),
            (row.bonus is None, "не указан бонус")) if failed), None)
        if reason:
            skipped[reason] = skipped.get(reason, 0) + 1
        else:
            rows.append(row)
    if coverage is not None:
        coverage.append(f"Взято смен {len(rows)} из {len(rows)+sum(skipped.values())}.")
        coverage.extend(f"{label} — {n}." for label, n in skipped.items())
    if not rows:
        return None

    def mean(key):
        values = [getattr(r, key) for r in rows]
        return ratio(sum(values), len(values)) if None not in values else None

    def integer(key):
        values = [getattr(r, key) for r in rows]
        if None in values:
            return None
        return int((D(sum(values)) / len(values)).to_integral_value(rounding="ROUND_HALF_UP"))

    # Эффективный расход и цена воспроизводят среднюю стоимость топлива.
    km = sum(r.km for r in rows)
    litres = sum(r.litres for r in rows)
    if sum(r.fuel for r in rows) and (not mean("km") or not ratio(litres, km, 100)):
        raise ValueError("Расход топлива при таком среднем пробеге нельзя перенести в сценарий. "
                         "Создайте сценарий вручную.")
    return dict(name=f"По истории · смен {len(rows)}", basis="net", amount=mean("net"),
                bonus=mean("bonus"), withdrawal=mean("fee"), km=mean("km"),
                minutes=integer("minutes"), orders=integer("orders"),
                extra=ratio(sum(r.item.extra for r in rows), len(rows)),
                price=ratio(sum(r.fuel for r in rows), litres), burn=ratio(litres, km, 100))


def plan(request, pk=None):
    instance = get_object_or_404(Scenario, pk=pk) if pk else None
    initial = {} if pk else preset()
    coverage = []
    if not pk and request.method == "GET" and request.GET.get("history"):
        try:
            history = historical(coverage)
        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect(url("plans"))
        if history is None:
            messages.error(request, " ".join(coverage) + " Нужна смена с чистым итогом, известным бонусом, результатом, временем и пробегом.")
            return redirect(url("plans"))
        initial.update(history)
    if not pk and request.method == "GET" and request.GET.get("copy"):
        if not request.GET["copy"].isdecimal() or len(request.GET["copy"]) > 18:
            raise Http404
        source = get_object_or_404(Scenario, pk=request.GET["copy"])
        initial.update({k: getattr(source, k) for k in ScenarioForm.Meta.fields})
        initial["name"] = ("Копия · " + source.name)[:80]
    if not pk and request.method == "GET" and request.GET.get("draft"):
        cmd = request.session.get("input_draft", {})
        if (cmd.get("action") != "scenario" or cmd.get("nonce") != request.GET["draft"]
                or cmd.get("owner") != request.user.pk or cmd["ambiguities"]):
            raise Http404
        initial.update({k:v for k,v in cmd["parameters"].items() if k in ScenarioForm.Meta.fields})
        if "amount" in initial and "basis" not in cmd["parameters"]:
            initial["basis"] = ""
    form = ScenarioForm(request.POST if request.method == "POST" else None, instance=instance, initial=initial)
    return editor(request, form, "Сценарий", lambda _: url("plans"), url("plans"),
                  intro=" ".join(coverage), scenario_help=True)


def fields(obj):
    return {f.name: f.value_from_object(obj) for f in obj._meta.fields if f.name != "token"}


def export(request, kind):
    now = today()
    with transaction.atomic():
        shifts = list(Shift.objects.all())
        rows = [calculate(s) for s in shifts]
        payments = list(Payment.objects.all())
        scenarios = list(Scenario.objects.all())
        from .models import CounterReading
        readings = list(CounterReading.objects.values())
        goals = list(Goal.objects.all())
        schedules = list(Schedule.objects.all())
        params = Defaults.objects.first()
    if kind == "json":
        response = JsonResponse({
            "version": 1, "units": "₽, км, л, мин, %, л/100 км, ₽/л, ₽/км",
            "counter_readings": readings, "goals": [fields(g) for g in goals], "schedules": [fields(s) for s in schedules],
            "parameters": fields(params) if params else {},
            "shifts": [dict(fields(r.item), future=r.item.day > now, calculated={k: v for k, v in vars(r).items() if k != "item"}, goal_count=r.item.goal_count)
                       for r in rows],
            "payments": [dict(fields(p), future=p.day > now) for p in payments], "scenarios": [fields(p) for p in scenarios],
        }, json_dumps_params={"ensure_ascii": False, "indent": 2})
    elif kind == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response.write("\ufeff")
        writer = csv.writer(response, delimiter=";", quoting=csv.QUOTE_ALL)
        writer.writerow(["Дата", "Валовой, ₽", "После удержаний, ₽", "Топливо, ₽", "Вывод, ₽",
                         "Прочие, ₽", "Остаток, ₽", "Прибыль, ₽", "Минуты", "Км", "Заказы",
                         "Бонус, ₽", "Оценка", "Комментарий", "Промежутки", "Вручения для цели", "Будущая дата — вне факта"])
        for r in rows:
            if r.item.archived:
                continue
            note = r.item.comment
            if note.lstrip().startswith(("=", "+", "-", "@")):
                note = "'" + note
            values = [r.item.day, r.gross, r.net, r.fuel, r.fee, r.item.extra, r.result, r.profit,
                      r.minutes, r.km, r.orders, r.bonus, "да" if r.estimated else "нет", note, r.item.interval_text, r.item.goal_count, "да" if r.item.day > now else "нет"]
            writer.writerow(str(x).replace(".", ",") if isinstance(x, D) else x for x in values)
    else:
        raise Http404
    response["Content-Disposition"] = f'attachment; filename="delivery.{kind}"'
    return response

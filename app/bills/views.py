from datetime import date, timedelta
from django.core.paginator import Paginator
from django.db import transaction
from django.views.decorators.http import require_http_methods
from core.modules import enabled
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe
from core.dates import today
from core.records import persist
from .forms import BillForm, PayForm, apply_payment
from .models import Bill, Payment, BalanceReading, Paycheck, scope_label
from .plan import schedule, events, month, previous_plan, debt_changes


@require_safe
def finances(request):
    from .monthly import overview

    day = today()
    try:
        start = date.fromisoformat(request.GET.get("month", "") + "-01")
        if not 2 <= start.year <= 9998:
            raise ValueError
    except ValueError:
        start = day.replace(day=1)
    scope = request.GET.get("scope")
    scope = scope if scope in ("ip", "me") else ""
    context = overview(start, day, scope)
    if enabled("delivery") and not scope and not context["past"]:
        from delivery.outlook import planning
        context["plan"] = planning(start, day, context["current"]["shift_days"])
    return render(request, "bills/month.html", context)


def home(request):
    day = today()
    try:
        start = date.fromisoformat(request.GET.get("month", "") + "-01")
        if not 2 <= start.year <= 9998:
            raise ValueError
    except ValueError:
        start = day.replace(day=1)
    scope = request.GET.get("scope")
    scope = scope if scope in ("ip", "me") else ""
    all_bills = Bill.objects.all()
    if scope:
        all_bills = all_bills.filter(scope=scope)
    bills = list(all_bills.filter(closed=False))
    calendar = []
    months = [start.replace(month=n) for n in range(1, 13)]
    year = [dict(day=d, planned=0, paid=0) for d in months]
    for b in bills:
        rows = schedule(b)
        b.next_amount = rows[0].amount if rows else b.amount
        b.end = rows[-1].due if rows else None
        if rows:
            for row in rows:
                if row.due.year == start.year:
                    year[row.due.month - 1]["planned"] += row.amount
                    if row.due.month == start.month:
                        calendar.append((row.due, row.amount, b))
        else:
            for bucket in year:
                entries = events(b, bucket["day"], rows)
                if entries:
                    bucket["planned"] += b.amount
                    if bucket["day"] == start:
                        calendar.extend(entries)
    if not scope and enabled("desk"):
        from desk.calendar import deadlines
        calendar.extend(deadlines(start, month(start, 1, 1)))
    calendar.sort(key=lambda event: event[0])
    payments = Payment.objects.filter(reversed_at=None, day__year=start.year)
    if scope:
        payments = payments.filter(before__scope=scope)
    unknown_year = 0
    for when, amount, section in payments.values_list("day", "amount", "before__scope"):
        year[when.month - 1]["paid"] += amount
        if section not in ("me", "ip"):
            unknown_year += amount
    paid = payments.filter(day__gte=start, day__lt=month(start, 1, 1)).select_related("bill").order_by("-day", "-pk")
    wages = list(Paycheck.in_month(start)) if scope != "ip" else []
    return render(request, "bills/home.html", dict(
        wages=wages, wages_total=sum(w.amount for w in wages),
        kinds=Bill._meta.get_field("kind").choices, bills=bills, closed=all_bills.filter(closed=True),
        debt=sum(b.balance for b in bills if b.kind == "loan"), today=day, scope=scope,
        calendar=calendar, paid=paid, paid_total=sum(p.amount for p in paid),
        unknown_month=sum(p.amount for p in paid if p.before.get("scope") not in ("me", "ip")),
        unknown_year=unknown_year,
        year=year, year_plan=sum(m["planned"] for m in year), year_paid=sum(m["paid"] for m in year),
        plan_total=year[start.month - 1]["planned"], start=start,
        prev=month(start, -1, 1), following=month(start, 1, 1)))


def paycheck(request, pk=None):
    from django.urls import reverse
    from django.db import DatabaseError
    from django.shortcuts import redirect
    from .forms import PaycheckForm
    obj = get_object_or_404(Paycheck, pk=pk) if pk else Paycheck(day=today())
    form = PaycheckForm(request.POST if request.method == "POST" else None, instance=obj)
    if not pk:
        form.fields.pop("archived")
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            saved = persist(form)
        except DatabaseError:
            status = 503
            form.add_error(None, "Ошибка записи. Повторите позже.")
        else:
            if saved:
                return redirect(reverse("bills:home") + saved.day.strftime("?month=%Y-%m#salary"))
            status = 409
            form.add_error(None, "Выплата изменилась. Откройте запись заново.")
    return render(request, "bills/paycheck.html", {"form": form}, status=status)


def trend(request):
    now = today()
    scope = request.GET.get("scope", "")
    if scope not in ("me", "ip", ""):
        scope = ""
    start, end = now.replace(day=1) - timedelta(days=1), now
    result, error = None, False
    try:
        start = date.fromisoformat(request.GET.get("from", str(start)))
        end = date.fromisoformat(request.GET.get("to", str(end)))
        if not start < end <= now:
            raise ValueError
    except ValueError:
        error = True
    else:
        loans = Bill.objects.filter(kind="loan").prefetch_related("readings", "payments")
        result = debt_changes(loans, start, end, scope)
    return render(request, "bills/trend.html", dict(scope=scope, start=start, end=end,
                                                   now=now, result=result, error=error))


def detail(request, pk):
    b = get_object_or_404(Bill, pk=pk)
    rows = schedule(b)
    return render(request, "bills/detail.html", dict(
        b=b, rows=rows, interest=sum(r.interest for r in rows), total=sum(r.amount for r in rows),
        last=rows[-1] if rows else None, payments=b.payments.select_related("receipt") if enabled("drive") else b.payments.all()))


def compare(request, pk, payment_id):
    p = get_object_or_404(Payment.objects.select_related("bill"), pk=payment_id, bill_id=pk,
                          early=True, bill__kind="loan")
    before, after = previous_plan(p.before), previous_plan(p.after)
    return render(request, "bills/compare.html", dict(
        p=p, before=before, after=after,
        difference=before["interest"] - after["interest"]))


def edit(request, pk=None, kind=None):
    if pk:
        b = get_object_or_404(Bill, pk=pk)
    elif kind in dict(Bill._meta.get_field("kind").choices):
        b = Bill(kind=kind, scope="ip" if request.GET.get("scope") == "ip" else "me")
    else:
        raise Http404
    original = (b.balance, b.scope, b.closed) if pk else None
    form = BillForm(request.POST if request.method == "POST" else None, instance=b)
    if form.is_valid():
        try:
            schedule(b)
        except ValueError as exc:
            form.add_error(None, str(exc))
        else:
            with transaction.atomic():
                saved = persist(form)
                if (saved and saved.kind == "loan"
                        and original != (saved.balance, saved.scope, saved.closed)):
                    BalanceReading.objects.get_or_create(
                        bill=saved, revision=saved.revision,
                        defaults=dict(day=today(), scope=saved.scope, name=saved.name,
                                      balance=None if saved.closed and saved.balance else saved.balance))
            if saved:
                return redirect("bills:detail", pk=saved.pk)
            return conflict()
    return render(request, "bills/form.html", dict(form=form, b=b))


def snapshot(b):
    return {"name": b.name, "scope": b.scope, "months": b.months, "closed": b.closed, "revision": b.revision, "anchor": b.anchor,
        "rate": str(b.rate) if b.rate is not None else None, "yearly": b.yearly,
        "due": b.due.isoformat(), "amount": str(b.amount) if b.amount is not None else None,
        "balance": str(b.balance) if b.balance is not None else None}


def conflict():
    return HttpResponse("Данные изменились. Обновите страницу обязательства.", status=409)


def pay(request, pk):
    b = get_object_or_404(Bill, pk=pk)
    form = PayForm(b, request.POST if request.method == "POST" else None)
    if form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            current = Bill.objects.get(pk=pk)
            if current.closed or current.revision != data["loan_revision"] or Payment.objects.filter(token=data["token"]).exists():
                return conflict()
            payment = form.save(commit=False)
            payment.token = data["token"]
            payment.bill = current
            payment.before = snapshot(current)
            try:
                apply_payment(current, data)
            except ValueError as exc:
                form.add_error(None, str(exc))
            else:
                current.revision += 1
                current.save()
                payment.after = snapshot(current)
                payment.save()
                return redirect("bills:detail", pk=pk)
    return render(request, "bills/form.html", dict(form=form, b=b, paying=True))


@require_POST
@transaction.atomic
def undo(request, pk):
    b = get_object_or_404(Bill, pk=pk)
    payment = b.payments.filter(reversed_at=None).first()
    if not payment or str(payment.pk) != request.POST.get("payment") or b.revision != payment.after["revision"]:
        return conflict()
    for key in ("due", "amount", "balance", "months", "closed"):
        setattr(b, key, payment.before[key])
    b.revision += 1
    b.save()
    payment.reversed_at = timezone.now()
    payment.save()
    return redirect("bills:detail", pk=pk)


@require_http_methods(["GET", "POST"])
@transaction.atomic
def receipt(request, pk, payment_id):
    if not enabled("drive"):
        raise Http404
    from drive.models import Document
    p = get_object_or_404(Payment.objects.select_related("receipt"), pk=payment_id, bill_id=pk)
    back = f"/bills/{pk}/#payment-{p.pk}"
    if request.method == "POST":
        selected = request.POST.get("document", "")
        if selected == "detach":
            doc = None
        elif selected.isascii() and selected.isdigit() and len(selected) <= 18:
            doc = get_object_or_404(Document, pk=int(selected))
        else:
            return HttpResponse("Выберите файл", status=400)
        if p.receipt_id == (doc.pk if doc else None):
            return redirect(back)
        if (str(p.revision) != request.POST.get("revision")
                or (doc and (p.reversed_at or p.receipt_id))):
            return conflict()
        p.receipt = doc
        p.revision += 1
        p.save(update_fields=["receipt", "revision", "updated"])
        return redirect(back)
    if p.receipt_id or p.reversed_at:
        return redirect(back)
    query = request.GET.get("q", "").strip()[:220]
    documents = Document.objects.select_related("folder", "blob")
    if query:
        documents = [doc for doc in documents if query.casefold() in doc.name.casefold()]
    page = Paginator(documents, 20).get_page(request.GET.get("page"))
    return render(request, "bills/receipt.html", dict(p=p, back=back, page=page, query=query))


@transaction.atomic
def export(request):
    data = {}
    for model in (Bill, Payment, BalanceReading, Paycheck):
        fields = [f.attname for f in model._meta.fields if f.name != "token"]
        data[model._meta.model_name] = list(model.objects.values(*fields))
    for row in data["payment"]:
        before = row["before"]
        row["recorded_name"] = before.get("name")
        row["recorded_scope"] = scope_label(before)
        if not enabled("drive"):
            row.pop("receipt_id", None)
    if enabled("drive"):
        from drive.models import Document
        data["receipts"] = list(Document.objects.filter(receipt_payments__isnull=False).distinct().values(
            "id", "name", "folder_id", "blob_id", "blob__digest", "blob__size"))
    response = JsonResponse(data, json_dumps_params={"ensure_ascii": False, "indent": 2})
    response["Content-Disposition"] = 'attachment; filename="obligations.json"'
    return response

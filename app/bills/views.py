from datetime import date
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from core.dates import today
from core.records import persist
from .forms import BillForm, PayForm, apply_payment
from .models import Bill, Payment
from .plan import schedule, events, month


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
    for b in bills:
        rows = schedule(b)
        b.next_amount = rows[0].amount if rows else b.amount
        b.end = rows[-1].due if rows else None
        calendar.extend(events(b, start, rows))
    calendar.sort(key=lambda event: event[0])
    paid = Payment.objects.filter(bill__in=all_bills, reversed_at=None, day__gte=start,
                                  day__lt=month(start, 1, 1)).select_related("bill").order_by("-day", "-pk")
    return render(request, "bills/home.html", dict(
        kinds=Bill._meta.get_field("kind").choices, bills=bills, closed=all_bills.filter(closed=True),
        debt=sum(b.balance for b in bills if b.kind == "loan"), today=day, scope=scope,
        calendar=calendar, paid=paid, paid_total=sum(p.amount for p in paid),
        plan_total=sum(amount for _, amount, _ in calendar), start=start,
        prev=month(start, -1, 1), following=month(start, 1, 1)))


def detail(request, pk):
    b = get_object_or_404(Bill, pk=pk)
    rows = schedule(b)
    return render(request, "bills/detail.html", dict(
        b=b, rows=rows, interest=sum(r.interest for r in rows), total=sum(r.amount for r in rows),
        last=rows[-1] if rows else None, payments=b.payments.all()))


def edit(request, pk=None, kind=None):
    if pk:
        b = get_object_or_404(Bill, pk=pk)
    elif kind in dict(Bill._meta.get_field("kind").choices):
        b = Bill(kind=kind, scope="ip" if request.GET.get("scope") == "ip" else "me")
    else:
        raise Http404
    form = BillForm(request.POST if request.method == "POST" else None, instance=b)
    if form.is_valid():
        try:
            schedule(b)
        except ValueError as exc:
            form.add_error(None, str(exc))
        else:
            saved = persist(form)
            if saved:
                return redirect("bills:detail", pk=saved.pk)
            return conflict()
    return render(request, "bills/form.html", dict(form=form, b=b))


def snapshot(b):
    return {"months": b.months, "closed": b.closed, "revision": b.revision, "anchor": b.anchor,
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


def export(request):
    data = {}
    for model in (Bill, Payment):
        fields = [f.attname for f in model._meta.fields if f.name != "token"]
        data[model._meta.model_name] = list(model.objects.values(*fields))
    response = JsonResponse(data, json_dumps_params={"ensure_ascii": False, "indent": 2})
    response["Content-Disposition"] = 'attachment; filename="obligations.json"'
    return response

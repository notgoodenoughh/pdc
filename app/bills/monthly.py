"""Сводка по записям. План использует только ещё не закрытые сроки."""
from datetime import timedelta
from decimal import Decimal as D
from .models import Bill, Payment, Paycheck
from .plan import events, month, schedule
from delivery.finance import calculate, ratio
from delivery.models import Schedule, Shift, Payment as TripPayment


def month_facts(start, today, scope):
    end = min(month(start, 1, 1) - timedelta(days=1), today)
    section = (start, end)
    include_work = scope != "ip"
    include_delivery = not scope
    wages = list(Paycheck.objects.filter(archived=False, day__range=section)) if include_work else []
    salary = sum((w.amount for w in wages if w.kind == "salary"), D(0))
    advance = sum((w.amount for w in wages if w.kind == "advance"), D(0))
    payments = Payment.objects.filter(day__range=section, reversed_at=None).select_related("bill")
    if scope:
        payments = payments.filter(before__scope=scope)
    paid = sum((p.amount for p in payments), D(0))
    unknown = sum((p.amount for p in payments if p.before.get("scope") not in ("me", "ip")), D(0))
    rows = []
    separate = []
    if include_delivery:
        rows = [calculate(s) for s in Shift.objects.filter(day__range=section, archived=False)]
        separate = list(TripPayment.objects.filter(day__range=section, archived=False))
    complete = [r for r in rows if r.result is not None]
    delivery = sum((r.result for r in complete), D(0))
    income = salary + advance + delivery
    has_income = bool(wages or complete)
    has_data = bool(has_income or payments)
    return dict(start=start, end=end, include_work=include_work, include_delivery=include_delivery,
                salary=salary, advance=advance, wages=salary+advance if wages else None,
                income=income if has_income else None, delivery=delivery if complete else None,
                incomplete=len(rows)-len(complete), estimated=sum(r.estimated for r in complete),
                shift_days={r.item.day for r in rows}, count=len(rows), done=len(complete),
                separate=sum((p.amount for p in separate), D(0)), unknown=unknown,
                paid=paid, result=income-paid if has_data else None,
                other=sum((p.amount for p in payments if p.bill.kind not in ("subscription", "loan")), D(0)),
                subscriptions=sum((p.amount for p in payments if p.bill.kind=="subscription"), D(0)),
                early=sum((p.amount for p in payments if p.early), D(0)),
                loans=sum((p.amount for p in payments if p.bill.kind=="loan"), D(0)))


def overview(start, today, scope):
    current = month_facts(start, today, scope)
    previous = month_facts(month(start, -1, 1), today, scope)
    past = start < today.replace(day=1)
    upcoming = []
    overdue = []
    if not past:
        bills = Bill.objects.filter(closed=False)
        if scope:
            bills = bills.filter(scope=scope)
        for bill in bills:
            rows = schedule(bill)
            upcoming.extend(events(bill, start, rows))
            if bill.due < start and start == today.replace(day=1):
                overdue.append(bill)
        upcoming.sort(key=lambda x:x[0])
    due = sum((amount for _,amount,_ in upcoming),D(0))
    result = current["result"]
    after = None if past or (result is None and not upcoming) else (result or D(0))-due
    loan_total = current["loans"] + sum((a for _, a, b in upcoming if b.kind == "loan"), D(0))
    income = current["income"]
    load = ratio(loan_total, income, 100) if income and income > 0 and not current["incomplete"] else None
    return dict(loan_total=loan_total, load=load, current=current, previous=previous, past=past, upcoming=upcoming, overdue=overdue,
                due=due, after=after, scope=scope, today=today, start=start,
                debt_start=start-timedelta(days=1), following=month(start,1,1), prev=previous["start"])


def planning(start, today, worked):
    """Базовый темп на один рабочий день без будущих бонусов."""
    first = max(today,start)
    last = month(start,1,1)-timedelta(days=1)
    selected = set(Schedule.objects.filter(month=start).values_list("days",flat=True).first() or [])
    days = [(first+timedelta(days=i)) for i in range((last-first).days+1)]
    days = [(d, d.isoformat() in selected) for d in days if d not in worked]
    history = Shift.objects.filter(archived=False,day__range=(today-timedelta(days=89),today))
    groups = {}
    for shift in history:
        groups.setdefault(shift.day,[]).append(calculate(shift))
    usable = [rows for rows in groups.values() if all(r.without is not None for r in rows)]
    total = sum((r.without for rows in usable for r in rows),D(0))
    timed = [rows for rows in usable if all(r.minutes and r.minutes>0 for r in rows)]
    duration = sum(r.minutes for rows in timed for r in rows)
    earnings = sum((r.without for rows in timed for r in rows),D(0))
    return dict(earnings=earnings, minutes=duration, timed=len(timed), days=days, count=len(usable), samples=len(groups),
                average=ratio(total,len(usable)) if usable else None,
                hourly=ratio(earnings,duration,60) if duration else None)

"""Оценка на полные месячные периоды. Только Decimal, округление до копейки."""
import calendar
from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
from typing import NamedTuple
from types import SimpleNamespace


class Row(NamedTuple):
    due: date
    amount: D
    interest: D
    principal: D
    remaining: D


def month(start, offset, anchor):
    year, m = divmod(start.year * 12 + start.month - 1 + offset, 12)
    return date(year, m + 1, min(anchor, calendar.monthrange(year, m + 1)[1]))


def money(value):
    return value.quantize(D(".01"), rounding=ROUND_HALF_UP)


def schedule(bill):
    if bill.closed or bill.kind != "loan":
        return []
    with localcontext() as ctx:
        ctx.prec = 48
        debt = bill.balance
        rate = bill.rate / 1200
        payment = bill.amount
        if payment is None:
            payment = money(debt * rate / (1 - (1 + rate) ** -bill.months) if rate else debt / bill.months)
        rows = []
        for i in range(600):
            interest = money(debt * rate)
            principal = min(debt, payment - interest)
            if not bill.amount and i + 1 == bill.months:
                principal = debt
            if principal <= 0:
                raise ValueError("Платёж не покрывает проценты и часть долга. Проверьте сумму или срок.")
            debt -= principal
            rows.append(Row(month(bill.due, i, bill.anchor), principal + interest, interest, principal, debt))
            if not debt:
                return rows
        raise ValueError("Срок больше 600 платежей. Проверьте сумму и ставку.")


def previous_plan(data):
    bill = SimpleNamespace(kind="loan", closed=data["closed"], due=date.fromisoformat(data["due"]),
                           anchor=data["anchor"], balance=D(data["balance"]), rate=D(data["rate"]),
                           amount=D(data["amount"]) if data["amount"] is not None else None,
                           months=data["months"])
    rows = schedule(bill)
    return dict(balance=bill.balance, rate=bill.rate, rows=rows, interest=sum(r.interest for r in rows),
                end=rows[-1].due if rows else None, next=rows[0].amount if rows else 0)


def events(bill, start, rows):
    if bill.kind == "loan":
        return [(r.due, r.amount, bill) for r in rows if r.due.replace(day=1) == start]
    gap = (start.year - bill.due.year) * 12 + start.month - bill.due.month
    if gap < 0 or (gap and bill.kind == "once") or (bill.yearly and gap % 12):
        return []
    return [(month(bill.due, gap, bill.anchor), bill.amount, bill)]


class Reading(NamedTuple):
    revision: int
    day: date
    balance: D | None
    scope: str | None
    name: str | None


def debt_changes(loans, start, end, scope):
    """Остатки на конец дня по последнему подтверждению. Платежи за (start, end]."""
    rows, changes = [], []
    total = unknown = D(0)
    for loan in loans:
        observations = [Reading(r.revision, r.day, r.balance, r.scope, r.name) for r in loan.readings.all()]
        paid = D(0)
        for payment in loan.payments.all():
            if payment.reversed_at or payment.day > end:
                continue
            data = payment.after
            section = payment.before.get("scope")
            observations.append(Reading(data["revision"], payment.day, D(data["balance"]),
                                        section, payment.before.get("name")))
            if payment.day > start and (not scope or section == scope):
                paid += payment.amount
                if section not in ("me", "ip"):
                    unknown += payment.amount

        def latest(day):
            # Поздно внесённый платёж может быть датирован раньше создания карточки.
            record = max((r for r in observations if r.day <= day), key=lambda r: r.revision, default=None)
            if record and (not scope or record.scope == scope):
                return record

        a, b = latest(start), latest(end)
        if scope and not (paid or a or b or (not observations and loan.scope == scope)):
            continue
        change = None
        if a and b and a.balance is not None and b.balance is not None and b.day > start:
            change = a.balance - b.balance
            changes.append(change)
        total += paid
        rows.append(dict(loan=loan, name=(b or a).name if b or a else None,
                         first=a, last=b, paid=paid, change=change))
    return dict(items=rows, change=sum(changes) if changes else None, paid=total, unknown=unknown,
                paired=len(changes))

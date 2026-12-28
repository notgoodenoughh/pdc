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
    return dict(balance=bill.balance, rows=rows, interest=sum(r.interest for r in rows),
                end=rows[-1].due if rows else None, next=rows[0].amount if rows else 0)


def events(bill, start, rows):
    if bill.kind == "loan":
        return [(r.due, r.amount, bill) for r in rows if r.due.replace(day=1) == start]
    gap = (start.year - bill.due.year) * 12 + start.month - bill.due.month
    if gap < 0 or (gap and bill.kind == "once") or (bill.yearly and gap % 12):
        return []
    return [(month(bill.due, gap, bill.anchor), bill.amount, bill)]

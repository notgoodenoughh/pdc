"""Версия 1. Все суммы в рублях. None — неизвестная величина."""
from collections import defaultdict
from decimal import localcontext
from functools import wraps
from decimal import Decimal as D, ROUND_CEILING, ROUND_HALF_UP
from types import SimpleNamespace
from .periods import duration, interval_minutes

ZERO = D(0)


def precise(function):
    # Три множителя до 12 цифр, затем ставки и суммы за период.
    @wraps(function)
    def wrapped(*args, **kwargs):
        with localcontext() as ctx:
            ctx.prec = 64
            return function(*args, **kwargs)
    return wrapped


def money(value):
    return D(value).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def total(*values):
    return None if not values or None in values else sum(values, ZERO)


def less(value, *costs):
    cost = total(*costs)
    return None if value is None or cost is None else value - cost


def ratio(a, b, scale=1):
    return money(D(a) * scale / b) if a is not None and b else None


def charge(fixed, percent, base):
    if fixed is not None:
        return fixed
    if percent is None or base is None:
        return None
    return money(max(ZERO, base) * percent / 100)


def earnings(item, amount, commission_rate=None):
    commission = charge(None, commission_rate, amount) if commission_rate is not None else total(
        item.service, item.park)
    if item.basis == "net":
        net, tax = amount, item.tax
        credited = net
        gross = total(net, tax, commission)
    else:
        credited = less(amount, commission) if item.basis == "gross" else amount
        gross = amount if item.basis == "gross" else total(amount, commission)
        tax = charge(item.tax, item.tax_rate, credited)
        net = less(credited, tax)
    fee = charge(item.withdrawal, item.withdrawal_rate, net)
    return gross, commission, tax, net, fee, credited


@precise
def calculate(item, forecast=False):
    if item.formula != 1:
        raise ValueError("Неизвестная версия расчёта")
    amount, bonus = item.amount, item.bonus
    rate = None
    if forecast:
        rate = item.commission_rate
        base = less(amount, bonus)
        if item.per_order is not None and item.orders is not None:
            base = money(item.per_order * item.orders)
        if base is not None:
            base = money(base * (100 + (item.growth or ZERO)) / 100)
        bonus = bonus if item.include_bonus else ZERO
        amount = total(base, bonus)
    gross, commission, tax, net, fee, credited = earnings(item, amount, rate)
    minutes = item.minutes if forecast else duration(item.start, item.end, item.minutes)
    if not forecast and getattr(item, "extra_times", None):
        minutes = interval_minutes(item.intervals)
    litres = None if forecast else item.litres
    measured = litres is not None
    if not measured:
        if item.km == 0:
            litres = ZERO
        elif item.km is not None and item.burn is not None:
            litres = item.km * item.burn / 100
    fuel = ZERO if litres == 0 else (
        money(litres * item.price) if litres is not None and item.price is not None else None)
    wear = ZERO if item.km == 0 else (
        money(item.wear * item.km) if item.wear is not None and item.km is not None else None)
    costs = total(fuel, fee, item.extra)
    result = less(net, costs)
    profit = less(result, wear)
    # Сравнение при неизменных фиксированных удержаниях.
    _, _, _, base_net, base_fee, _ = earnings(item, less(amount, bonus), rate)
    without = less(base_net, base_fee, item.extra, fuel)
    outlay = total(item.extra, fee)
    cash = less(credited, outlay)
    expenses = less(gross, result)
    estimated = (forecast or getattr(item, "estimated", False) or
                 (item.basis != "net" and item.tax is None and tax is not None) or
                 (item.withdrawal is None and fee is not None) or
                 (not measured and fuel is not None and fuel != 0))
    return SimpleNamespace(
        fee_estimated=item.withdrawal is None and fee is not None and fee != 0,
        item=item, amount=amount, bonus=bonus, gross=gross, commission=commission, tax=tax,
        net=net, fee=fee, credited=credited, outlay=outlay, cash=cash, minutes=minutes,
        km=item.km, orders=item.orders, litres=litres, fuel=fuel, wear=wear, costs=costs,
        expenses=expenses, share=ratio(expenses, gross, 100), result=result, profit=profit,
        without=without, impact=less(result, without), hourly=ratio(result, minutes, 60),
        per_km=ratio(result, item.km), per_order=ratio(result, item.orders), estimated=estimated)


@precise
def forecast(plan):
    row = calculate(plan, True)
    count = plan.shifts * plan.weeks + plan.additional
    row.count = count
    for name in ("result", "profit", "net", "orders", "km", "minutes", "costs", "fuel", "without"):
        value = getattr(row, name)
        setattr(row, "sum_" + name, None if value is None else value * count)
    row.required = None
    if plan.goal == 0:
        row.required = 0
    elif plan.goal is not None and row.result is not None and row.result > 0:
        row.required = (plan.goal / row.result).to_integral_value(rounding=ROUND_CEILING)
    row.gap = less(row.sum_result, plan.goal)
    return row


def weighted(rows, key, scale=1):
    pairs = [(r.result, getattr(r, key)) for r in rows
             if r.result is not None and getattr(r, key)]
    return ratio(sum(a for a, _ in pairs), sum(b for _, b in pairs), scale), len(pairs)


@precise
def summarize(rows, payments):
    complete = [r for r in rows if r.result is not None]
    ranked = sorted(complete, key=lambda r: r.result)
    sums = {}
    counts = {}
    for key in ("net", "gross", "expenses", "costs", "fuel", "orders", "km", "minutes", "cash",
                "result", "profit", "fee", "tax", "commission", "wear", "outlay", "credited"):
        values = [getattr(r, key) for r in rows if getattr(r, key) is not None]
        sums[key], counts[key] = sum(values) if values else None, len(values)
    compare = [r for r in complete if r.without is not None]
    timed_pairs = [r for r in compare if r.minutes and r.minutes > 0]
    paired_minutes = sum(r.minutes for r in timed_pairs)
    paid_result = sum((r.result for r in compare), ZERO)
    gain = sum((r.impact for r in compare), ZERO)
    bonus_stats = dict(
        timed=len(timed_pairs),
        hourly=ratio(sum(r.result for r in timed_pairs), paired_minutes, 60),
        base_hourly=ratio(sum(r.without for r in timed_pairs), paired_minutes, 60),
        per_hour=ratio(sum(r.impact for r in timed_pairs), paired_minutes, 60),
        share=ratio(gain, paid_result, 100) if paid_result > 0 else None,
        positive=sum(r.without <= 0 < r.result for r in compare),
        paid=sum(r.bonus > 0 for r in compare),
    )
    hourly, timed = weighted(complete, "minutes", 60)
    hourly_rows = [r for r in complete if r.hourly is not None]
    per_km, driven = weighted(complete, "km")
    per_order, ordered = weighted(complete, "orders")
    days = defaultdict(list)
    for r in rows:
        days[r.item.day].append(r)
    daily = [(day, total(*(r.result for r in group)), weighted(group, "minutes", 60)[0])
             for day, group in sorted(days.items())]
    paid = sum((p.amount for p in payments), ZERO)
    movement = (sums["cash"] or ZERO) - paid if counts["cash"] == len(rows) else None
    return dict(bonus_stats=bonus_stats, sums=sums, counts=counts, n=len(rows), done=len(complete),
                high=max(hourly_rows, key=lambda r: r.hourly, default=None),
                low=min(hourly_rows, key=lambda r: r.hourly, default=None),
                estimates=sum(r.estimated for r in complete),
                cash_estimated=any(r.fee_estimated or r.item.estimated for r in rows),
                average=ratio(sums["result"], len(complete)), hourly=hourly, timed=timed,
                per_km=per_km, driven=driven, per_order=per_order, ordered=ordered,
                best=ranked[-1] if ranked else None, worst=ranked[0] if ranked else None,
                losses=sum(r.result < 0 for r in complete), daily=daily,
                with_bonus=total(*(r.result for r in compare)),
                without=total(*(r.without for r in compare)),
                impact=total(*(r.impact for r in compare)), compared=len(compare),
                paid=paid, movement=movement if rows or payments else None)

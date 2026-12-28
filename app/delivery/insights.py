"""Статистика по фактическим сменам и обратный расчёт чистого итога."""
from decimal import Decimal as D, ROUND_CEILING
from math import ceil

from .finance import charge, precise, ratio, total


@precise
def thresholds(row):
    plan = row.item

    def minimum(*parts):
        needed = total(row.fuel, plan.extra, *parts)
        if needed is None:
            return None
        if plan.withdrawal is not None:
            return needed + plan.withdrawal
        if plan.withdrawal_rate is None or (plan.withdrawal_rate == 100 and needed):
            return None
        # Монотонный остаток после вывода, округляемого до копейки.
        lo, hi = 0, ceil(needed * 10000 / (100 - plan.withdrawal_rate)) if needed else 0
        while lo < hi:
            mid = (lo + hi) // 2
            amount = D(mid) / 100
            if amount - charge(None, plan.withdrawal_rate, amount) >= needed:
                hi = mid
            else:
                lo = mid + 1
        return D(lo) / 100

    wanted = None
    if row.minutes and plan.desired is not None:
        wanted = (D(plan.desired) * row.minutes / 60).quantize(D(".01"), rounding=ROUND_CEILING)
    return dict(base=minimum(), wear=minimum(row.wear), target=minimum(wanted),
                full=minimum(wanted, row.wear))


@precise
def breakdown(rows, now):
    def group(label, selected):
        timed = [r for r in selected if r.minutes and r.result is not None]
        paired = [r for r in timed if r.without is not None]

        def hourly(sample, attr):
            return ratio(sum(getattr(r, attr) for r in sample), sum(r.minutes for r in sample), 60)

        return dict(label=label, n=len(timed), count=len(selected), minutes=sum(r.minutes for r in timed),
                    estimates=sum(r.estimated for r in timed), hourly=hourly(timed, "result"),
                    paired=len(paired), with_bonus=hourly(paired, "result"), without=hourly(paired, "without"))

    days = [group(label, [r for r in rows if r.item.day.weekday() == i])
            for i, label in enumerate("Пн Вт Ср Чт Пт Сб Вс".split())]
    bands = [group(label, [r for r in rows if r.item.start and r.item.start.hour // 6 == i])
             for i, label in enumerate(["00–06", "06–12", "12–18", "18–24"])]
    costs = [r for r in rows if r.km and r.costs is not None]
    full = [r for r in costs if r.wear is not None]
    return dict(current=days[now.weekday()], groups=days + [
        group("Будни", [r for r in rows if r.item.day.weekday() < 5]),
        group("Выходные", [r for r in rows if r.item.day.weekday() >= 5])],
        bands=bands, cost=ratio(sum(r.costs for r in costs), sum(r.km for r in costs)),
        full=ratio(sum(r.costs + r.wear for r in full), sum(r.km for r in full)),
        cost_n=len(costs), full_n=len(full))

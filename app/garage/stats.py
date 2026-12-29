from decimal import Decimal as D, ROUND_HALF_UP


def rate(value, divisor):
    if not divisor or divisor < 0:
        return None
    return (D(value) / divisor).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def metrics(car, entries):
    # Один интервал начинается после первой полной заправки.
    readings = [x.odometer for x in entries if x.odometer is not None]
    initial = car.odometer if car and car.odometer is not None else (readings[0] if readings else None)
    km = readings[-1] if readings else initial
    start = None
    litres = D(0)
    burn = None
    missing = False
    costs = [e for e in entries if e.kind != "meter" or e.paid is not None]
    known_paid = [e.paid for e in costs if e.paid is not None]
    fuel_paid = [e.paid for e in costs if e.kind == "fuel" and e.paid is not None]
    paid = sum(known_paid, D(0)) if known_paid else None
    fuel = sum(fuel_paid, D(0)) if fuel_paid else None
    missing_paid = len(costs) - len(known_paid)
    for x in entries:
        if x.kind != "fuel":
            continue
        x.price = rate(x.paid, x.litres) if x.paid is not None else None
        if start is not None:
            if x.litres is None:
                missing = True
            litres += x.litres or 0
        if x.full and x.odometer is not None:
            if start is not None:
                burn = None if missing else rate(litres * 100, x.odometer - start)
            start, litres, missing = x.odometer, D(0), False
    last = initial
    known = work = 0
    bad_split = False
    for row in entries:
        if row.odometer is None:
            continue
        if row.work_km is not None:
            interval = row.odometer - last
            if (not car or car.odometer is None) and not known and row.odometer == readings[0]:
                bad_split = True
            elif 0 <= row.work_km <= interval:
                known += interval
                work += row.work_km
            else:
                bad_split = True
        last = row.odometer
    inconsistent = any(b < a for a, b in zip([initial] + readings, readings))
    distance = km - initial if initial is not None and not inconsistent else None
    return dict(km=km, distance=distance, paid=paid, fuel=fuel, missing_paid=missing_paid,
                cost=rate(paid, distance) if paid is not None and not missing_paid else None,
                known=known, work=work, personal=known-work, bad_split=bad_split,
                unknown=distance-known if distance is not None else None,
                burn=None if inconsistent else burn, inconsistent=inconsistent)

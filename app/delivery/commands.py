"""Параметры на языке ShiftForm. Расчёты остаются в finance."""
import re
from datetime import date, timedelta

from core.russian import normalize
from core.records import persist
from .forms import ShiftForm, PARAMS
from .models import Defaults, Shift
from .finance import calculate, summarize
from .periods import bounds

NUMBER = r"(\d+(?:\.\d+)?)(?![\d.:])"
RULES = {
    "amount": r"(?:заработал[аи]?|получил[аи]?|доход|итог(?: яндекс про)?|яндекс про|выручка)(?: был[ао]?)? ",
    "km": r"(?:пробег(?: был)?|проехал[аи]?) ",
    "extra": r"(?:дополнительные расходы|доп расходы|прочие расходы|расходы|парковка) ",
    "price": r"(?:бензин по|топливо по|цена (?:литра|бензина|топлива)) ",
    "bonus": r"(?:включенный бонус|в том числе бонус|из них бонус|бонус в итоге) ",
    "pending": r"(?:ожидаемый бонус|невыплаченный бонус) ",
    "tax": r"налог ",
    "service": r"комиссия яндекса ",
    "park": r"комиссия парка ",
    "withdrawal": r"(?:вывод|комиссия за вывод) ",
}
MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()


def parse(text, today, previous=None):
    s = normalize(text)
    params = {}
    issues = []

    def add(key, val):
        if key in params and params[key] != val:
            issues.append("Разные значения одного поля")
        params[key] = val

    for word, delta in (("сегодня", 0), ("вчера", 1), ("позавчера", 2)):
        if re.search(r"\b"+word+r"\b", s):
            add("day", (today-timedelta(days=delta)).isoformat())
    try:
        for d, m, y in re.findall(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", s):
            add("day", date(int(y), int(m), int(d)).isoformat())
        for d, m, y in re.findall(r"\b(\d{1,2}) ("+"|".join(MONTHS)+r")(?: (\d{4}))?\b", s):
            add("day", date(int(y or today.year), MONTHS.index(m)+1, int(d)).isoformat())
    except ValueError:
        issues.append("Проверьте дату")
    action = "create_shift"
    if re.search(r"сравни|статистик|сколько заработал|чистый доход|доход (?:в час|на километр)", s):
        period = "week" if "недел" in s else "month" if "месяц" in s else "day"
        on = date.fromisoformat(params.get("day", today.isoformat()))
        if "прошл" in s:
            on = bounds({"period":period, "on":on.isoformat()})[0]-timedelta(days=1)
        return "stats", {"period":period, "on":on.isoformat()}, [], issues
    if re.search(r"что если|сценарий|смоделируй|прогноз", s):
        action = "scenario"
    if re.search(r"отмени|удали|не записывай|переведи|(?:минус|[-−]) \d|процент|%|или |(?:около|примерно) \d", s):
        issues.append("Нужны точные значения без альтернатив")
    for key, pattern in RULES.items():
        for value in re.findall(r"\b"+pattern+NUMBER, s):
            add(key, value)
    for pattern, key in [(r" (?:км|километр\w*)\b", "km"), (r" заказ\w*", "orders"),
                         (r" вручен\w*", "handoffs")]:
        for match in re.finditer(r"\b"+NUMBER+pattern, s):
            if not re.search(r"(?:на|/) $", s[:match.start()]):
                add(key, match[1])
    for m in re.finditer(r"\b"+NUMBER+r" (?:л|литр\w*)\b( (?:на|/) (?:100|сотню))?", s):
        if m[2]:
            add("burn", m[1])
        elif re.search(r"(?:потратил[аи]?|израсходовал[аи]?|ушло) $", s[:m.start()]):
            add("litres", m[1])
        else:
            issues.append("Уточните литры — потратил или на сотню")
    if re.search(r"без (?:дополнительных )?расходов|расходов не было",s):
        add("extra","0")
    if re.search(r"без комиссии за вывод|без вывода",s):
        add("withdrawal","0")
    if re.search(r"без бонус\w*|бонус\w* не было", s):
        add("bonus", "0")
    if re.search(r"\bбонус\w* \d", s) and not {"bonus","pending"} & params.keys():
        issues.append("Уточните — включённый бонус или ожидаемый бонус")
    if re.search(r"\d+(?:\.\d+)? (?:тыс\b|миллион|косар|доллар|евро|бакс)|\bне \d|\bзаправил|\bвместо\b", s):
        issues.append("Уточните сумму в рублях или единицы измерения")
    if re.search(r"до (?:удержаний|комиссий)|валовой", s):
        add("basis", "gross")
    if re.search(r"после удержаний|после комиссий и налога|яндекс про|на руки", s):
        add("basis", "net")
    if "после комиссий до налога" in s or "после комиссий , до налога" in s:
        add("basis", "day")
    clock = r"(\d{1,2})(?::(\d{2}))?(?: (утра|вечера|дня|ночи))?"
    for h, mi, am, k, mj, pm in re.findall(r"\bс "+clock+r" (?:до|по) "+clock+r"\b", s):
        left, right = int(h), int(k)
        if am in ("вечера","дня") and left < 12:
            left += 12
        if right < 12 and (pm in ("вечера","дня") or (not pm and am == "вечера" and right+12>left)):
            right += 12
        if not am and left < 12 and not mi and not pm:
            issues.append("Укажите часы в формате 18:00 до 22:00")
        add("start", f"{left:02}:{mi or '00'}")
        add("end", f"{right:02}:{mj or '00'}")
    if re.search(r"\bс \d", s) and "start" not in params:
        issues.append("Уточните начало и конец смены")
    if "burn" in params and "litres" in params:
        issues.append("Укажите фактически потраченные литры или расход на сотню")
    if "start" in params and params["start"]==params["end"]:
        issues.append("Начало совпадает с окончанием")
    if previous:
        if not params:
            issues.append("Не понял исправление")
        params = {**previous, **params}
    missing = [k for k in ("day","amount","basis") if k not in params] if action=="create_shift" else []
    return action, params, missing, list(dict.fromkeys(issues))


def prepare(cmd):
    p = cmd["parameters"]
    if cmd["action"] == "scenario":
        if "amount" in p and "basis" not in p:
            cmd["ambiguities"].append("Уточните, доход до или после удержаний")
        return
    if cmd["action"] != "create_shift":
        return
    defaults = Defaults.objects.filter(pk=1).first()
    if defaults:
        for key in PARAMS.split():
            value = getattr(defaults, key)
            if value is not None:
                p.setdefault(key, str(value))
    form = shift_form(cmd)
    if not form.is_valid():
        for field in form.errors:
            if field not in cmd["missing_fields"]:
                cmd["ambiguities"].extend(map(str, form.errors[field]))


def shift_form(cmd):
    return ShiftForm({**cmd["parameters"], "revision":0, "token":cmd["id"]})


def describe(cmd):
    p = cmd["parameters"]
    if cmd["action"] == "stats":
        first, last = bounds(p)
        rows = [calculate(s) for s in Shift.objects.filter(day__range=(first,last), archived=False)]
        summary = summarize(rows, [])
        def money(x):
            return "—" if x is None else str(x)+" ₽"
        return (f"Смен с итогом {summary['done']} из {len(rows)}\n"
                f"Чистый итог {money(summary['sums']['result'])}\n"
                f"В час {money(summary['hourly'])} · за км {money(summary['per_km'])}\n"
                + "\n".join(f"{r.item.day} · {money(r.result)}" for r in rows[:8]))
    labels = dict(ShiftForm.base_fields["basis"].choices)
    return "\n".join(f"{ShiftForm.base_fields[k].label} — {labels.get(v,v) if k=='basis' else v}"
                     for k,v in p.items() if k in ShiftForm.base_fields)


def execute(cmd):
    if cmd["action"] != "create_shift" or cmd["missing_fields"] or cmd["ambiguities"]:
        return None
    form = shift_form(cmd)
    if form.is_valid():
        return persist(form)

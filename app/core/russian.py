"""Ограниченная грамматика чисел. Не вычисляет выражения."""
import re

NUM = {w: i for i, w in enumerate(
    "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split())}
NUM.update({w: i*10 for i, w in enumerate("двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто".split(), 2)})
NUM.update({w: i*100 for i, w in enumerate("сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот".split(), 1)})
NUM.update(dict(одна=1, одну=1, две=2, нуль=0))
NUM.update({w: i for i, w in enumerate("часа двух трех четырех пяти шести семи восьми девяти десяти одиннадцати двенадцати".split(), 1) if i > 1})


def normalize(text):
    text = text.lower().replace("ё", "е").replace("яндекс.про", "яндекс про").replace("—", " ")
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", "", text)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    text = re.sub(r"(?<=\d)\s*(км|руб|литр|л|₽)\b",r" \1",text)
    words = re.findall(r"\w+|[^\s\w]", text)
    out = []
    total = group = 0
    limit = 1000
    active = False
    for word in words + [""]:
        if word in NUM:
            value = NUM[word]
            if value >= limit:
                out.append(str(total + group))
                total = group = 0
            active = True
            group += value
            limit = 100 if value >= 100 else 10 if value >= 20 else 0
        elif word in ("тысяча", "тысячи", "тысяч", "тысячу") and not total:
            if not active and out and out[-1].isdigit():
                group = int(out.pop())
            total = (group or 1) * 1000
            active, group, limit = True, 0, 1000
        else:
            if active:
                out.append(str(total + group))
            total = group = 0
            active, limit = False, 1000
            out.append(word)
    s = " ".join(out).strip()
    s = re.sub(r"(?<=\d) ([.:]) (?=\d)", r"\1", s)
    s = re.sub(r"(\d+) (?:целых|целая) (\d{1,2}) (десяты[хе]|соты[хе])", lambda m:
               m[1]+"."+m[2].zfill(2 if m[3].startswith("сот") else 1), s)
    s = re.sub(r"(\d+) руб\w* (\d{1,2}) коп\w*", lambda m: m[1]+"."+m[2].zfill(2)+" руб", s)
    return re.sub(r"(\d+) (?:с половиной|и половина)", r"\1.5", s)

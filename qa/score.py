"""PYTHONPATH=app. Слоты, полная фраза, WER после нормализации чисел."""
from pathlib import Path
from datetime import date
import json
import re
import django
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE","core.settings")
django.setup()
from delivery.commands import parse
from core.russian import normalize


def words(s):
    return re.findall(r"\d+(?:\.\d+)?|[а-я]+", normalize(s))


def distance(a,b):
    cost = list(range(len(b)+1))
    for i,x in enumerate(a):
        row = [i+1]
        for j,y in enumerate(b):
            row.append(min(row[-1]+1,cost[j+1]+1,cost[j]+(x!=y)))
        cost = row
    return cost[-1]


cases = [x.split("|") for x in Path("qa/phrases.md").read_text(encoding="utf-8").splitlines()]
for mode in ("text","1","4"):
    rows = ([{"text":x} for x,_ in cases] if mode=="text" else
            json.loads(Path("private/recognition"+mode+".json").read_bytes()))
    assert len(rows)==len(cases)*(1 if mode=='text' else 2)
    errors = size = correct = slots = financial = matched = complete = 0
    for i,row in enumerate(rows):
        ref, expected = cases[i%len(cases)]
        want = dict(x.split("=") for x in expected.split())
        action,got,missing,issues = parse(row["text"],date(2026,12,29))
        errors += distance(words(ref),words(row["text"]))
        size += len(words(ref))
        complete += not issues and all(got.get(k)==v for k,v in want.items())
        for k,v in want.items():
            slots += 1
            correct += got.get(k)==v
            if k in ("amount","price","extra","bonus","pending","withdrawal","park"):
                financial += 1
                matched += got.get(k)==v
        if issues or not want.items()<=got.items():
            print(i,got,issues)
    print(mode, "WER", errors,size, "slots",correct,slots,"money",matched,financial,
          "all",complete,len(rows),"ms",sum(x.get("ms",0) for x in rows),"duration",sum(x.get("seconds",0) for x in rows))

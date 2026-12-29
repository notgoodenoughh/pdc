"""Замер рендеринга в изолированной временной БД во время декодирования."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
import tempfile
import os
import time
import sys
import django
from django.core.management import call_command
from django.test import Client
from django.db import connections
from core.media_voice import transcribe

with tempfile.TemporaryDirectory(dir="private") as root:
    os.environ.update(DJANGO_SETTINGS_MODULE="core.settings",PDC_DATA=str(Path(root).resolve()))
    django.setup()
    from django.contrib.auth.models import User
    call_command("migrate",verbosity=0)
    client = Client(HTTP_HOST="localhost")
    client.force_login(User.objects.create_user(username="owner"))

    def sample():
        times = []
        for _ in range(25):
            before = time.perf_counter()
            assert client.get("/delivery/").status_code==200
            times.append(round(1000*(time.perf_counter()-before),2))
            time.sleep(.015)
        print("median, p96", median(times),sorted(times)[-2])

    client.get('/delivery/')
    sample()
    os.environ["PDC_DATA"]=str(Path("private").resolve())
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(transcribe,Path("private/phrases/0.wav").read_bytes(),sys.argv[1])
        sample()
        print("overlap",not future.done())
        print(future.result()["usage"])
    connections.close_all()

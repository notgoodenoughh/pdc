"""Проверка точного архива без установки на телефон и доступа к данным."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import zipfile

sys.path.insert(0, str(Path.cwd()))
from ops.control import bundle

digest, contents = bundle()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    with tarfile.open(fileobj=io.BytesIO(contents)) as archive:
        archive.extractall(root, filter="data")
    for item in (root / "wheels").glob("*.whl"):
        with zipfile.ZipFile(item) as whl:
            whl.extractall(root / "vendor")
    env = dict(os.environ, PYTHONPATH=str(root / "vendor"), PDC_DATA=str(root / "db"))
    def manage(*command):
        subprocess.run([sys.executable, "-S", "app/manage.py", *command], cwd=root,
                       env=env, check=True)

    manage("migrate", "--noinput", "--verbosity=0")
    manage("shell", "--settings=core.poco", "-c", """
from django.test import Client
from django.contrib.auth.models import User
import secrets
owner=User.objects.create_user("owner",password=secrets.token_urlsafe(24))
c=Client(HTTP_HOST="192.168.1.10:8443",enforce_csrf_checks=True)
assert c.get("/").status_code == 301
assert c.get("/delivery/",secure=True).status_code == 302
assert c.get("/login/",secure=True).status_code == 200
assert c.cookies["__Host-pdc-csrf"]["secure"]
assert c.post("/login/",secure=True).status_code == 403
c.force_login(owner)
assert c.get("/delivery/",secure=True).status_code == 200
assert c.get("/delivery/",secure=True,HTTP_HOST="bad.invalid").status_code == 400
""")
    print("Release:", digest)

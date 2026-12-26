import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

with tempfile.TemporaryDirectory() as temp:
    os.environ["PDC_DATA"] = temp
    os.environ["DJANGO_SETTINGS_MODULE"] = "core.settings"
    sys.path.insert(0, str(Path("app").resolve()))
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from django.test import Client
    call_command("migrate", verbosity=0)
    call_command("migrate", "core", "zero", verbosity=0)
    assert "core_workspace" not in connection.introspection.table_names()
    call_command("migrate", verbosity=0)
    pw=secrets.token_urlsafe(30)
    with patch("core.management.commands.owner.getpass", return_value=pw):
        call_command("owner")
    call_command("owner")
    client=Client(HTTP_HOST="127.0.0.1")
    assert client.post("/login/", {"password":pw}).status_code==302
    assert client.get("/").status_code==200
    with patch("core.management.commands.owner.getpass", return_value=secrets.token_urlsafe(30)):
        call_command("owner",reset=True)
    assert client.get("/").status_code==302
    connection.close()
    print("PASS initial migrate, reverse, reapply, owner, reset")



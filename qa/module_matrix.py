"""Диагностика отключения пакетов только во временной базе, без SSH."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path.insert(0, str(APP))


def probe(mode, disabled):
    from core import settings
    import django
    modules = settings.MODULES
    settings.MODULES = tuple(row for row in modules if row[0] not in disabled)
    if mode == "remove":
        settings.INSTALLED_APPS = [p for p in settings.INSTALLED_APPS if p not in disabled]
    config_module = "core.settings"
    os.environ["DJANGO_SETTINGS_MODULE"] = config_module
    django.setup()
    from django.core.management import call_command
    from django.test import Client
    from django.contrib.auth.models import User
    if mode == "seed":
        call_command("migrate", interactive=False, verbosity=0)
        User.objects.create_user("owner")
        from desk.models import Task
        Task.objects.create(title="Пример")
    call_command("check", verbosity=0)
    client = Client(HTTP_HOST="localhost", raise_request_exception=False)
    client.force_login(User.objects.get(username="owner"))
    print([client.get(path).status_code for path in ["/", "/settings/", "/organizer.json",
          *("/" + prefix + "/" for _, prefix, _ in modules)]])
    if not disabled:
        from desk.models import Task
        assert Task.objects.filter(title="Пример").count() == 1


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if not os.environ.get("PDC_MATRIX") or os.environ.get("PDC_DATA") != os.environ["PDC_MATRIX"]:
            sys.exit("Запустите без аргументов для изолированной проверки.")
        try:
            probe(sys.argv[1], sys.argv[2:])
        except Exception as error:
            print(type(error).__name__, str(error).splitlines()[0][:155])
            sys.exit(1)
    else:
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, PDC_DATA=root, PDC_MATRIX=root, PYTHONUTF8="1")
            def run(mode, disabled):
                result = subprocess.run([sys.executable, __file__, mode, *disabled], env=env,
                                        capture_output=True, encoding="utf-8")
                print(mode, ",".join(disabled) or "-", result.stdout.strip().splitlines()[-1], flush=True)
                if not disabled:
                    result.check_returncode()
            run("seed", [])
            packages = ["delivery", "desk", "garage", "drive", "bills"]
            for mode in ("remove", "routes"):
                for name in packages:
                    run(mode, [name])
                for i in range(2, 6):
                    run(mode, packages[:i])
            run("restore", [])

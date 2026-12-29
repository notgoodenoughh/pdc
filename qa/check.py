"""Воспроизводимая локальная проверка. Никаких SSH, GitHub и установки."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="Пропустить браузеры и сборку архива")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    py = sys.executable
    manage = [py, "app/manage.py"]
    steps = [
        [*manage, "check"], [*manage, "makemigrations", "--check", "--dry-run"],
        [*manage, "test", "core", "delivery", "desk", "garage", "drive", "bills"], [py, "-m", "unittest"],
        *([py, "qa/" + check + ".py"] for check in
          ("review", "audit", "organizer", "delivery_migration", "bills_migration", "lifecycle", "preupdate")),
        ["git", "diff", "--check"], ["git", "diff", "--cached", "--check"],
    ]
    if not args.quick:
        steps.append([py, "qa/release.py"])
        for suite in ("--header", "--mobile"):
            for options in ([], ["--iphone"]):
                steps.append(["node", "qa/browser.cjs", *options, suite])
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, PYTHONUTF8="1", PDC_DATA=tmp)
        env.pop("DJANGO_SETTINGS_MODULE", None)
        modules = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
        if modules.is_dir():
            env.setdefault("NODE_PATH", str(modules))
        for command in steps:
            label = " ".join(command[1:])
            print(">", label, flush=True)
            try:
                if subprocess.run(command, cwd=root, env=env).returncode:
                    failures.append(label)
            except OSError as exc:
                print(exc)
                failures.append(label)
    if failures:
        print("С ошибками", failures)
    else:
        print("Пройдено проверок", len(steps))
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())

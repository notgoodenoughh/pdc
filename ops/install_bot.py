"""Установить только новую службу бота после подтверждения владельца."""
from pathlib import Path
from control import run, pack


def install():
    archive = pack([(Path("ops/bot.py"), "bot.py"), (Path("ops/pdc-bot"), "run")])
    result = run("""set -eu
umask 077
cd "$HOME/pdc"
test -s telegram.token
test "$(stat -c %a telegram.token)" = 600
test -f current/app/desk/telegram.py
svc="$PREFIX/var/service"
test ! -e "$svc/pdc-bot"
test ! -e "$svc/.pdc-bot-install"
mkdir -m 700 bot
cd bot
tar xf -
sh -n run
export PDC_DATA="$HOME/pdc/data" PYTHONPATH="$HOME/pdc/current/vendor:$HOME/pdc/current/app"
export DJANGO_SETTINGS_MODULE=core.poco
python -B -c 'import django,bot; django.setup(); from desk.telegram import accept_text; from desk.models import Task; from core.backup_status import backup_status; print("OK")'
mkdir -m 700 "$svc/.pdc-bot-install"
install -m 700 run "$svc/.pdc-bot-install/run"
mv -T "$svc/.pdc-bot-install" "$svc/pdc-bot"
""", archive)
    print(result.decode().strip())


if __name__ == "__main__":
    install()

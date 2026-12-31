set -eu
umask 077
root="$HOME/pdc"
cd "$root"
release="$root/releases/$1"
test -f "$release/app/poco.py"
test -f "$root/tls/server.key"
mkdir -p data
touch "$root/update.running"
export PYTHONPATH="$release/vendor" PDC_DATA="$root/data" PYTHONDONTWRITEBYTECODE=1
cd "$release"
python - <<'PY'
from pathlib import Path
from zipfile import ZipFile
from importlib.metadata import version
for wheel in Path("wheels").glob("*.whl"):
    assert str(wheel).endswith("-none-any.whl")
    with ZipFile(wheel) as archive:
        archive.extractall("vendor")
for line in Path("requirements.txt").read_text().splitlines():
    name, expected = line.split("==")
    assert version(name) == expected
PY
sed "s|@ROOT@|$root|g" ops/nginx.conf > gateway.conf
nginx -t -p "$root/" -c "$release/gateway.conf"
mkdir -p testdata
PDC_DATA="$release/testdata" python app/manage.py test core delivery desk garage drive bills --noinput
python app/manage.py check --deploy --settings=core.poco
# Сервисы устанавливаются один раз, каждый запуск читает current заново.
service="$PREFIX/var/service"
for name in pdc-web pdc-gateway; do
    dest="$service/$name"
    if [ -e "$dest" ]; then
        grep -q '^# PDC managed v1' "$dest/run"
    fi
done
if [ -L "$root/current" ]; then
    old=$(readlink "$root/current")
    echo "previous=$old"
    # Каждая попытка получает отдельный каталог. После начала миграций
    # старый код автоматически запускать на изменённой схеме нельзя.
    backup_dir=$(mktemp -d "$root/pre-$1.XXXXXXXX")
    resume_old() {
        sv up "$service/pdc-web" || echo "pdc-web: проверьте состояние" >&2
        sv up "$service/pdc-gateway" || echo "pdc-gateway: проверьте состояние" >&2
    }
    trap resume_old EXIT
    sv down "$service/pdc-gateway"
    sv down "$service/pdc-web"
    python "$old/ops/snapshot.py" > "$backup_dir/snapshot.partial"
    test -s "$backup_dir/snapshot.partial"
    mv "$backup_dir/snapshot.partial" "$backup_dir/snapshot.age"
    echo "pre-update=$backup_dir/snapshot.age"
    trap - EXIT
fi
python app/manage.py migrate --noinput
if [ ! -e "$root/current" ]; then
    python app/manage.py shell -c 'from django.contrib.auth.models import User; assert not User.objects.exists()'
fi
ln -s "$release" "$root/next-$1"
mv -Tf "$root/next-$1" "$root/current"
for name in pdc-web pdc-gateway; do
    dest="$service/$name"
    if [ ! -e "$dest" ]; then
        mkdir "$root/$name"
        cp "$release/ops/$name" "$root/$name/run"
        chmod 700 "$root/$name/run"
        mv "$root/$name" "$dest"
    fi
done
if [ -n "${old:-}" ]; then
    sv up "$service/pdc-web"
    sv up "$service/pdc-gateway"
fi
# Служба остаётся отдельной от приложения. Старый скрипт сохраняем рядом с копией.
if [ -n "${backup_dir:-}" ] && [ -f "$root/auto/autonomous.py" ] && [ -e "$service/pdc-vault" ]; then
    restart_vault=0
    for script in vault.py autonomous.py; do
        if ! cmp -s "ops/$script" "$root/auto/$script"; then
            cp "$root/auto/$script" "$backup_dir/$script"
            cp "ops/$script" "$root/auto/$script.new"
            mv "$root/auto/$script.new" "$root/auto/$script"
            restart_vault=1
        fi
    done
    if [ "$restart_vault" = 1 ]; then
        sv restart "$service/pdc-vault"
    fi
fi
mv "$root/update.running" "$root/update.finished"
echo "active=$1"

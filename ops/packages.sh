set -eu
test "$(whoami)" = u0_a269
test "$PREFIX" = /data/data/com.termux/files/usr
# Без обновления существующих пакетов и без установки компилятора.
export LC_ALL=C
set -- --no-install-recommends --no-remove install python nginx age openssl-tool
plan=$(apt-get -s "$@")
echo "$plan" | grep '^0 upgraded, .*0 to remove'
apt-get -y "$@"
if [ -f "$PREFIX/var/service/nginx/down" ]; then sv down "$PREFIX/var/service/nginx"; fi
python -B -c 'import sqlite3,sys; print(sys.version,sqlite3.sqlite_version);assert sqlite3.connect(":memory:").execute("select 42").fetchone()==(42,)'
nginx -v
age --version
# end

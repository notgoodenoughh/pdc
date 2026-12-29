"""Использовать после согласования рабочего обновления, из корня проекта."""
import argparse
import hashlib
from pathlib import Path
from control import pack, run
from speech_assets import prepare, REV, FILES


def assets():
    prepare(Path("private/tinyasr"),Path("private"))
    folder = Path("private/speech")/REV[:8]
    license_file = folder/"LICENSE"
    license_file.write_bytes(license_file.read_bytes().replace(b"\r\n",b"\n"))
    names = [Path(f).name for f in FILES]+["LICENSE"]
    checks = "".join(hashlib.sha256((folder/n).read_bytes()).hexdigest()+"  "+n+"\n" for n in names)
    payload = pack([(folder/n,n) for n in names])
    run("""set -eu
umask 077
cd "$HOME/pdc/data"
mkdir -p speech
cd speech
d=$(mktemp -d ./incoming.XXXXXXXX)
cd "$d"
tar xf -
sha256sum -c - <<'END'
"""+checks+"""END
cd ..
test ! -e c2e03f26
mv -T "$d" c2e03f26
""",payload)


def bot():
    source = Path("ops/bot.py").read_bytes()
    result = run("""set -eu
umask 077
cd "$HOME/pdc"
test -f current/app/desk/voice.py
test -f data/speech/c2e03f26/en-ru-uk.tzf.gz
command -v ffmpeg
command -v node
cd bot
pending=$(mktemp ./bot-update.XXXXXXXX)
cat > "$pending"
echo '"""+hashlib.sha256(source).hexdigest()+"""  '"$pending" | sha256sum -c -
python -B -c 'import sys;compile(open(sys.argv[1],"rb").read(),sys.argv[1],"exec")' "$pending"
prev=$(mktemp ./bot-before.XXXXXXXX)
cp bot.py "$prev"
sv -w 60 down "$PREFIX/var/service/pdc-bot"
mv -T "$pending" bot.py
sv up "$PREFIX/var/service/pdc-bot"
sleep 3
sv status "$PREFIX/var/service/pdc-bot"
echo "$prev"
""",source)
    print(result.decode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step",choices=["assets","bot"])
    args = parser.parse_args()
    (assets if args.step=="assets" else bot)()
    print("OK",args.step)

"""Исполняем фрагмент установщика в изоляции с заменой sv и снимка."""
import os
import subprocess
import tempfile
from pathlib import Path
script=Path("ops/install.sh").read_text(encoding="utf-8")
section=script[script.index('    echo "previous='):script.index('\nfi\npython app/manage.py migrate')]
with tempfile.TemporaryDirectory() as tmp:
    bash="C:/Program Files/Git/bin/bash.exe" if os.name=="nt" else "bash"
    test='''set -eu
root=$PWD
old=old
service=stub
sv(){ echo "$*" >>events; }
python(){ echo "$2"; test "$2" != fail; }
''' + section.replace('"$old/ops/snapshot.py"', '"$old/ops/snapshot.py" "$2"')
    for status in ('first','second','fail'):
        result=subprocess.run([bash,'-c',test,'test','build',status],cwd=tmp,capture_output=True)
        assert result.returncode==int(status=='fail'),result.stderr
    copies=sorted(p.read_text().strip() for p in Path(tmp).rglob('*.age'))
    assert Path(tmp,'events').read_text().splitlines()[-2:]==['up stub/pdc-web','up stub/pdc-gateway']
    print('copies',copies,'services after failure',Path(tmp,'events').read_text().splitlines()[-2:])
    assert copies==['first','second']
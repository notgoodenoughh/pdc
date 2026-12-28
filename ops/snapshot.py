"""Запуск на POCO. В stdout уходит только зашифрованный снимок."""
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path.home() / "pdc"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from storage import snapshot

with tempfile.TemporaryDirectory(dir=root) as work:
    db = Path(work) / "pdc.sqlite3"
    snapshot(root / "data/pdc.sqlite3", db, database_only=True)
    recipient = (root / "recipient").read_text().strip()
    if "--external" in sys.argv:
        from filevault import upload_files
        upload_files(db, root, recipient)
    subprocess.run(["age", "-r", recipient, str(db)], check=True)

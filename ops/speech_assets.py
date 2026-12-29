"""Проверка локального checkout TinyASR и подготовка закрытой папки данных."""
import hashlib
import shutil
import sys
from pathlib import Path

REV = "c2e03f26442ab2e4b9e14c3919a85eede2f86d84"
FILES = {
    "web/tinyasr.wasm":"feaf674f85b66ff80243397f3c10f103d5eef92ffae277490601ea45af2eb0e7",
    "models/en-ru-uk.tzf.gz":"5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53",
    "models/silero_vad.onnx.gz":"4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
}


def prepare(source, target):
    folder = target/"speech"/REV[:8]
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name, digest in FILES.items():
        path = source/name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
        shutil.copyfile(path,folder/path.name)
    shutil.copyfile(source/"LICENSE",folder/"LICENSE")


if __name__ == "__main__":
    prepare(Path("private/tinyasr"),Path(sys.argv[1] if len(sys.argv)>1 else "private"))

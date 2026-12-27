"""Установка одного токена на POCO. Без запросов в Telegram."""
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc import SSH

PATTERN = r"[0-9]{5,20}:[A-Za-z0-9_-]{30,100}"
RECEIVER = r"""
import os, re, sys, stat
from pathlib import Path
data = sys.stdin.buffer.read(256)
if not re.fullmatch(PATTERN_BYTES, data):
    sys.exit(2)
root = Path.home() / "pdc"
if root.is_symlink() or not root.is_dir():
    sys.exit(3)
os.umask(0o077)
dest = root / "telegram.token"
try:
    output = dest.open("xb")
except FileExistsError:
    sys.exit(5)
with output:
    output.write(data)
    output.flush()
    os.fsync(output.fileno())
if dest.read_bytes() != data or stat.S_IMODE(dest.stat().st_mode) != 0o600:
    sys.exit(6)
print("stored")
""".replace("PATTERN_BYTES", repr(PATTERN.encode("ascii")))


def install(value):
    value = value.strip()
    if not re.fullmatch(PATTERN, value):
        raise ValueError("Скопируйте только токен целиком, без ссылки и текста сообщения.")
    reply = subprocess.run([*SSH, "python -B -c " + shlex.quote(RECEIVER)],
                           input=value.encode("ascii"), capture_output=True, timeout=22)
    if reply.returncode == 5:
        raise ValueError("Токен уже существует. Прежний файл сохранён без изменений.")
    if reply.returncode or reply.stdout.strip() != b"stored":
        raise ValueError("Запись не подтверждена. Проверьте подключение к POCO и статус файла.")


def main():
    import tkinter as tk
    from tkinter import messagebox, simpledialog
    root = tk.Tk()
    root.withdraw()
    try:
        value = simpledialog.askstring("PDC · Telegram", "Вставьте токен от BotFather (Ctrl+V).\n"
                                        "ОК — сохранить на POCO по SSH. Бот останется выключенным.",
                                        show="*", parent=root)
        if value is None:
            return
        try:
            install(value)
        except ValueError as exc:
            messagebox.showwarning("PDC", str(exc), parent=root)
        except (OSError, subprocess.SubprocessError):
            messagebox.showerror("PDC", "Не удалось подтвердить запись через SSH.", parent=root)
        else:
            messagebox.showinfo("PDC", "Токен сохранён на POCO. Проверены запись и права доступа.\n"
                                "Проверка через Telegram не выполнялась. Очистите буфер обмена.", parent=root)
    finally:
        root.destroy()


if __name__ == "__main__":
    main()

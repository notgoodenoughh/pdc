"""Один потребитель long polling. Нет файлов, произвольных URL и запуска оболочки."""
import json
import subprocess
import threading
from pathlib import Path

MAX_BYTES = 12*1024*1024
MAX_SAMPLES = 16000*60
GATE = threading.Lock()


def run(args, data, timeout):
    return subprocess.run(args, input=data, capture_output=True, timeout=timeout, check=True).stdout


def transcribe(data, ffmpeg="ffmpeg"):
    if not 0 < len(data) <= MAX_BYTES or not GATE.acquire(False):
        raise ValueError
    try:
        # Только контейнеры с аудио. Входные URL, плейлисты и внешние ссылки запрещены.
        pcm = run([ffmpeg, "-nostdin", "-v", "error", "-xerror", "-max_alloc", "33554432",
                   "-threads", "1", "-filter_threads", "1", "-protocol_whitelist", "pipe",
                   "-format_whitelist", "ogg,mp3,wav,flac,aac,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2",
                   "-i", "pipe:0", "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", "60.1",
                   "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1"], data, 15)
        if not 0 < len(pcm) <= MAX_SAMPLES*4:
            raise ValueError
        executable = Path(__file__).with_name("decode.js")
        raw = run(["node","--max-old-space-size=96",str(executable)], pcm, 90)
        result = json.loads(raw)
        if result["status"] != "ok" or len(result["text"]) > 1200:
            raise ValueError
        return result
    finally:
        GATE.release()

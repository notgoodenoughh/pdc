"""Запуск из корня проекта с PDC_DATA и PYTHONPATH=app."""
import subprocess
import sys
import time
from pathlib import Path
from core.media_voice import transcribe

ff = sys.argv[1] if len(sys.argv)>1 else "ffmpeg"


def audio(options):
    return subprocess.check_output([ff,"-nostdin","-v","error","-i","private/phrases/1.wav",
                                    *options.split(), "pipe:1"])


for kind, args in [
        ("opus","-c:a libopus -f ogg"),
        ("circle","-f lavfi -i color=size=96x96:rate=5 -shortest -c:v mpeg4 -c:a aac -movflags frag_keyframe+empty_moov -f mp4"),
        ("mp3","-f mp3"),
        ("noise","-f lavfi -i anoisesrc=color=brown:amplitude=0.08:seed=17 -filter_complex amix=inputs=2:duration=first -f flac")]:
    data = audio(args)
    start = time.monotonic()
    result = transcribe(data,ff)
    print(kind, round(time.monotonic()-start,3),result["loadMs"],result["ms"],result["usage"]["maxRSS"],result["text"])
    if kind!="noise":
        assert "2300" in result["text"]
for data in [b"invalid",b"#EXTM3U\n", audio("-af volume=0 -f flac"),audio("-af apad -t 62 -f flac")]:
    try:
        transcribe(data,ff)
    except (ValueError, subprocess.SubprocessError):
        continue
    raise AssertionError
print("PASS invalid, playlist, silence and >60 seconds")

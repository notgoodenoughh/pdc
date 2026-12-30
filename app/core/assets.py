"""Только общие ресурсы без данных владельца."""
import gzip
import hashlib
import struct
import plistlib
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_safe

ROOT = Path(__file__).parent
styles = b"\n".join((ROOT / "templates" / name).read_bytes() for name in (
    "style.html", "mobile.css.html", "paper.html", "dashboard.css.html"))
sources = {"css": styles + b"\n[hidden]{display:none!important}", "js": (ROOT / "pdc.js").read_bytes() + b"\n" + (ROOT / "tabs.js").read_bytes()}
# При смене разделов открытая вкладка не смешивает две версии навигации.
sources["js"] += b"\n// modules " + hashlib.sha256(
    repr(settings.MODULES).encode()).hexdigest()[:16].encode()
urls = {kind: f"/ui/{hashlib.sha256(data).hexdigest()[:20]}.{kind}" for kind, data in sources.items()}
compressed = {kind: gzip.compress(data, mtime=0) for kind, data in sources.items()}


@login_not_required
@require_safe
def icon(request, size):
    data = (ROOT / "icons" / f"{size}.png").read_bytes()
    mime = "image/png"
    if request.path == "/favicon.ico":
        # Один PNG внутри стандартного контейнера ICO.
        data = struct.pack("<HHHBBBBHHII", 0, 1, 1, size, size, 0, 0, 1, 32, len(data), 22) + data
        mime = "image/x-icon"
    response = HttpResponse(data, content_type=mime)
    response.static_ui = True
    return response


@login_not_required
@require_safe
def asset(request, kind):
    content_type = "text/css" if kind == "css" else "text/javascript"
    encodings = request.headers.get("Accept-Encoding", "").lower().split(",")
    zipped = "gzip" in (item.strip() for item in encodings)
    response = HttpResponse((compressed if zipped else sources)[kind], content_type=content_type + "; charset=utf-8")
    if zipped:
        response["Content-Encoding"] = "gzip"
    response["Vary"] = "Accept-Encoding"
    response.static_ui = True
    return response


@login_not_required
@require_safe
def manifest(request):
    return JsonResponse({
        "name": "PDC", "short_name": "PDC",
        "icons": [
            {"src": "/apple-touch-icon-180x180.png", "sizes": "180x180", "type": "image/png"},
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
        ],
    }, content_type="application/manifest+json")


@require_safe
def iphone_shortcut(request):
    # Только удаляемый ярлык. Адрес не зависит от заголовка Host или параметров запроса.
    profile = {
        "PayloadType": "Configuration", "PayloadVersion": 1,
        "PayloadIdentifier": "ru.pero-web.pdc.shortcut",
        "PayloadUUID": "F0CDB72B-BC67-42CC-B5B6-8193BB411D94",
        "PayloadDisplayName": "PDC · ярлык",
        "PayloadDescription": "Ярлык PDC на домашнем экране. Открывает сайт в Safari.",
        "PayloadRemovalDisallowed": False,
        "PayloadContent": [{
            "PayloadType": "com.apple.webClip.managed", "PayloadVersion": 1,
            "PayloadIdentifier": "ru.pero-web.pdc.shortcut.webclip",
            "PayloadUUID": "52F52F49-7E3D-4CDB-AE03-BAF804C8EA42",
            "PayloadDisplayName": "PDC", "Label": "PDC",
            "URL": "https://pdc.pero-web.ru:8443/",
            "Icon": (ROOT / "icons" / "180.png").read_bytes(),
            "IsRemovable": True, "FullScreen": False, "Precomposed": True,
        }],
    }
    response = HttpResponse(plistlib.dumps(profile), content_type="application/x-apple-aspen-config")
    response["Content-Disposition"] = 'attachment; filename="PDC-shortcut.mobileconfig"'
    return response

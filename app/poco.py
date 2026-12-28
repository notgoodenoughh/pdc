import os
from pathlib import Path
from django.core.wsgi import get_wsgi_application
from waitress import serve

os.environ["DJANGO_SETTINGS_MODULE"] = "core.poco"
socket = Path(os.environ["PDC_DATA"]).parent / "app.sock"
serve(get_wsgi_application(), unix_socket=str(socket), unix_socket_perms="600",
      url_scheme="https", threads=3, connection_limit=32, max_request_body_size=66 * 1024**2)

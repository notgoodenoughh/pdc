from django.core.management.base import BaseCommand
from django.core.wsgi import get_wsgi_application
from waitress import serve


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--port", type=int, default=8765)

    def handle(self, port, **options):
        self.stdout.write(f"PDC — http://127.0.0.1:{port}/   Ctrl+C для остановки")
        serve(get_wsgi_application(), host="127.0.0.1", port=port, max_request_body_size=6291456)


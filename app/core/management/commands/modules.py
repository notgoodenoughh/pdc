"""Настройка разделов до старта процессов PDC."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.modules import active


class Command(BaseCommand):
    help = "Показать разделы или изменить набор для следующего запуска."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--enable", nargs="+", metavar="MODULE")
        group.add_argument("--disable", nargs="+", metavar="MODULE")
        group.add_argument("--all", action="store_true")
        group.add_argument("--core-only", action="store_true")

    def handle(self, **options):
        catalog = {name: label for name, _, label in settings.MODULE_CATALOG}
        chosen = set(active())
        change = options["enable"] or options["disable"] or []
        if change or options["all"] or options["core_only"]:
            if "PDC_DISABLED_MODULES" in os.environ:
                raise CommandError("Настройки заданы через PDC_DISABLED_MODULES. Сначала уберите переменную.")
            if set(change) - catalog.keys():
                raise CommandError("Доступные имена: " + ", ".join(catalog))
            if options["core_only"]:
                chosen.clear()
            elif options["all"]:
                chosen = set(catalog)
            elif options["enable"]:
                chosen.update(change)
            else:
                chosen.difference_update(change)
            with NamedTemporaryFile(mode="w", dir=settings.DATA, delete=False, encoding="utf-8") as stream:
                stream.write(",".join(sorted(catalog.keys() - chosen)) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            Path(stream.name).replace(settings.MODULE_FILE)
            self.stdout.write("Сохранено. Перезапустите PDC и бот, если он используется.")
        for name, label in catalog.items():
            status = "включён" if name in chosen else "отключён"
            self.stdout.write(f"{name} · {label} · {status}")

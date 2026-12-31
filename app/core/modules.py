"""Настройки модулей общие для веб-процессов и бота."""
from contextvars import ContextVar
from importlib import import_module
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.apps import apps
from django.conf import settings
from django.db import transaction
from django.utils.module_loading import module_has_submodule

request_modules = ContextVar("request_modules", default=None)


def locked():
    return "PDC_DISABLED_MODULES" in os.environ


def selection():
    names = frozenset(package for package, _, _ in settings.MODULES)
    if locked():
        return names
    try:
        raw = (settings.DATA / "disabled-modules.txt").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return names
    if raw == "*":
        return frozenset()
    disabled = {s.strip() for s in raw.split(",") if s.strip()}
    if disabled.difference(package for package, _, _ in settings.MODULE_CATALOG):
        raise ValueError("Неизвестный модуль")
    return names - disabled


def active():
    current = request_modules.get()
    return selection() if current is None else current


def enabled(package):
    return package in active()


def fingerprint(names):
    return ",".join(sorted(names)) or "-"


def save_selection(chosen, previous):
    catalog = {name for name, _, _ in settings.MODULE_CATALOG}
    if locked() or not chosen <= catalog:
        raise ValueError("Недоступный набор модулей")
    with transaction.atomic():
        if fingerprint(selection()) != previous:
            return False
        with NamedTemporaryFile(mode="w", dir=settings.DATA, delete=False, encoding="utf-8") as stream:
            stream.write(",".join(sorted(catalog - chosen)) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        pending = Path(stream.name)
        try:
            pending.replace(settings.DATA / "disabled-modules.txt")
        finally:
            pending.unlink(missing_ok=True)
    return True


def dashboard(day):
    result = {}
    for package, _, _ in settings.MODULES:
        if enabled(package) and apps.is_installed(package) and module_has_submodule(import_module(package), "dashboard"):
            result.update(import_module(package + ".dashboard").summary(day))
    return result

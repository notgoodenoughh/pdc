"""Включённые возможности задаются на старте процесса."""
from importlib import import_module

from django.conf import settings
from django.apps import apps
from django.utils.module_loading import module_has_submodule


def active():
    return frozenset(package for package, _, _ in settings.MODULES)


def enabled(package):
    return package in active()


def dashboard(day):
    result = {}
    for package, _, _ in settings.MODULES:
        if apps.is_installed(package) and module_has_submodule(import_module(package), "dashboard"):
            result.update(import_module(package + ".dashboard").summary(day))
    return result

"""Профиль для nginx с обязательной проверкой клиента и приватным Unix-сокетом."""
from .settings import *

VAULT_STATE = DATA.parent / "auto"
ALLOWED_HOSTS = ["192.168.1.10", "pdc.pero-web.ru"]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 86400
SESSION_COOKIE_NAME = "__Host-pdc"
CSRF_COOKIE_NAME = "__Host-pdc-csrf"

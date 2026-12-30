import os
import secrets
from pathlib import Path

DATA = Path(os.environ.get("PDC_DATA", Path(__file__).resolve().parents[2] / "private")).resolve()
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
key = DATA / "django.key"
if not key.exists():
    with key.open("x", encoding="ascii") as f:
        f.write(secrets.token_urlsafe(64))
SECRET_KEY = key.read_text(encoding="ascii")
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
ROOT_URLCONF = "core.urls"
LOGIN_URL = "/login/"
LANGUAGE_CODE = "ru"
TIME_ZONE = "Europe/Moscow"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA / "pdc.sqlite3",
                         "OPTIONS": {"timeout": 5, "transaction_mode": "IMMEDIATE"}}}
# Пакет приложения, префикс URL, название. В urls.py модуля нужен путь с именем home.
MODULE_CATALOG = (("delivery", "delivery", "Яндекс Доставка"),
           ("desk", "desk", "Дела"), ("garage", "garage", "Авто"),
           ("drive", "files", "Файлы"), ("bills", "bills", "Платежи"))
# Таблицы всех установленных модулей сохраняются при отключении функций.
MODULE_FILE = DATA / "disabled-modules.txt"
selection = os.getenv("PDC_DISABLED_MODULES")
if selection is None:
    selection = MODULE_FILE.read_text(encoding="utf-8") if MODULE_FILE.exists() else ""
disabled = {part.strip() for part in selection.split(",") if part.strip()}
if disabled == {"*"}:
    disabled = {package for package, _, _ in MODULE_CATALOG}
if disabled.difference(package for package, _, _ in MODULE_CATALOG):
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured("Неизвестный модуль в PDC_DISABLED_MODULES")
MODULES = tuple(row for row in MODULE_CATALOG if row[0] not in disabled)
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024**2
DATA_UPLOAD_MAX_NUMBER_FILES = 1
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes",
                  "django.contrib.sessions", "django.contrib.messages", "core",
                  *(package for package, _, _ in MODULE_CATALOG)]
MIDDLEWARE = [
    "core.middleware.PrivatePages",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": [
                  "django.template.context_processors.request",
                  "django.contrib.messages.context_processors.messages",
                  "core.views.navigation",
              ]}}]
SESSION_COOKIE_NAME = "pdc_session"
CSRF_COOKIE_NAME = "pdc_csrf"
SESSION_COOKIE_AGE = 12 * 3600
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
# Только локальный HTTP на loopback. Перед рабочим запуском нужен профиль HTTPS.
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
DATA_UPLOAD_MAX_MEMORY_SIZE = 128 * 1024


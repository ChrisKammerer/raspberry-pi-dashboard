"""Django settings. Everything is configured through environment variables.

In the LXC, systemd/dashboard-manage load /etc/dashboard/dashboard.env and
/etc/dashboard/keys.env. Locally, `.env.dev` is loaded as a fallback; real
env vars always win.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env.dev")


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off")
    SECRET_KEY = "dev-only-insecure-key"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# Behind the homelab reverse proxy, which terminates HTTPS.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = env_bool("DJANGO_USE_X_FORWARDED_HOST")
SESSION_COOKIE_AGE = 60 * 60 * 24 * 90  # family logs in once a quarter, not daily
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG and env_bool("DJANGO_SECURE_COOKIES", True)

INSTALLED_APPS = [
    "unfold",  # must precede django.contrib.admin
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "dashboard",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": env("DASHBOARD_DB_PATH", str(BASE_DIR / "db.sqlite3")),
        "OPTIONS": {
            # The web app and the systemd timers write concurrently.
            "timeout": 20,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("DASHBOARD_TIMEZONE", "America/Chicago")  # default for new dashboards
USE_I18N = False
USE_TZ = True

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "messages"
LOGOUT_REDIRECT_URL = "login"

STATIC_URL = "static/"
STATIC_ROOT = Path(env("DASHBOARD_STATIC_ROOT", str(BASE_DIR / "staticfiles")))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("DASHBOARD_LOG_LEVEL", "INFO")},
}

# --- Dashboard app -------------------------------------------------------
DASHBOARD_OUTPUT_DIR = Path(env("DASHBOARD_OUTPUT_DIR", str(BASE_DIR / "out")))
# How Pis reach this app, e.g. https://dashboard.your-tailnet.ts.net (shown in admin)
DASHBOARD_PUBLIC_URL = env("DASHBOARD_PUBLIC_URL", "")
DASHBOARD_FONT = env("DASHBOARD_FONT")  # optional TTF override
DASHBOARD_DEFAULT_WIDTH = int(env("DISPLAY_WIDTH", "800"))
DASHBOARD_DEFAULT_HEIGHT = int(env("DISPLAY_HEIGHT", "480"))
DASHBOARD_MESSAGE_MAX_LENGTH = 140
# Calendar is optional and off per dashboard by default; the token is app-wide.
GOOGLE_TOKEN_PATH = Path(env("GOOGLE_TOKEN_PATH", str(BASE_DIR / "token.pickle")))

UNFOLD = {
    "SITE_TITLE": "Family Dashboards",
    "SITE_HEADER": "Family Dashboards",
    "SITE_SYMBOL": "dashboard",  # Material Symbols icon name
    "SHOW_HISTORY": True,
    "BORDER_RADIUS": "8px",
}

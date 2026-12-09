"""
Development settings for HelpDesk AI.

Uses local PostgreSQL when `DATABASE_URL` is configured, with optional SQLite
fallback strictly for local development convenience.
"""

import os

import dj_database_url

from config.storage import has_cloudinary_credentials

from .base import *  # noqa: F401, F403
from .base import BASE_DIR, csv_env

DEBUG = True

SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "dev-local-only-helpdesk-ai-insecure-key-do-not-use-in-production-9f42",
)

ALLOWED_HOSTS = csv_env("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")
CSRF_TRUSTED_ORIGINS = csv_env(
    "CSRF_TRUSTED_ORIGINS",
    "http://localhost:8000,http://127.0.0.1:8000",
)

_db_url = os.environ.get("DATABASE_URL", "").strip()
if _db_url:
    DATABASES = {
        "default": dj_database_url.config(
            default=_db_url,
            conn_max_age=60,
            conn_health_checks=True,
            ssl_require=os.environ.get("DB_SSL_REQUIRE", "False").lower() == "true",
        )
    }
else:
    # Optional SQLite fallback strictly for local development
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

MEDIA_ROOT = BASE_DIR / "media"

if has_cloudinary_credentials():
    STORAGES = {
        "default": {"BACKEND": "config.storage.AutoResourceCloudinaryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
else:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False

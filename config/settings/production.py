"""
Production settings for HelpDesk AI (Render + Render PostgreSQL + WhiteNoise + Cloudinary).

Enforces strict security controls:
- DEBUG=False
- SECRET_KEY from environment
- PostgreSQL required via DATABASE_URL (SQLite is forbidden)
- WhiteNoise compressed manifest static files
- Persistent Cloudinary media object storage
- HTTPS redirect, HSTS, and secure cookies behind Render's TLS proxy
"""

import os
from urllib.parse import urlparse

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401, F403
from .base import csv_env

DEBUG = False

SECRET_KEY = os.environ.get("SECRET_KEY", "").strip()
if not SECRET_KEY or SECRET_KEY.startswith("dev-") or len(SECRET_KEY) < 32:
    raise ImproperlyConfigured(
        "A strong production SECRET_KEY (>= 32 characters) must be provided via environment variables."
    )

# Host & CSRF Configuration (supports Render's RENDER_EXTERNAL_HOSTNAME automatically)
ALLOWED_HOSTS = csv_env("ALLOWED_HOSTS", "")
_render_hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if _render_hostname and _render_hostname not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_hostname)

if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("ALLOWED_HOSTS or RENDER_EXTERNAL_HOSTNAME must be configured in production.")

CSRF_TRUSTED_ORIGINS = csv_env("CSRF_TRUSTED_ORIGINS", "")
_render_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip()
if _render_url and _render_url not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(_render_url.rstrip("/"))

for host in ALLOWED_HOSTS:
    if host == "*":
        continue
    origin = f"https://*{host}" if host.startswith(".") else f"https://{host}"
    if origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(origin)

# PostgreSQL Database via DATABASE_URL (never use SQLite in production)
_database_url = os.environ.get("DATABASE_URL", "").strip()
if not _database_url:
    raise ImproperlyConfigured("DATABASE_URL must be set to a PostgreSQL connection string in production.")

if _database_url.lower().startswith("sqlite"):
    raise ImproperlyConfigured("SQLite is forbidden in production. Configure a PostgreSQL DATABASE_URL.")

_parsed_db = urlparse(_database_url)
_db_host = (_parsed_db.hostname or "").lower()
# Render internal URLs use private networking (e.g. dpg-xxx-a) without .render.com suffix;
# external URLs end with .render.com and require TLS.
_ssl_env = os.environ.get("DB_SSL_REQUIRE", "").strip().lower()
if _ssl_env in {"true", "1", "yes"}:
    _ssl_require = True
elif _ssl_env in {"false", "0", "no"}:
    _ssl_require = False
else:
    _ssl_require = "render.com" in _db_host

DATABASES = {
    "default": dj_database_url.config(
        default=_database_url,
        conn_max_age=600,
        conn_health_checks=True,
        ssl_require=_ssl_require,
    )
}

if DATABASES["default"].get("ENGINE") != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production database engine must be PostgreSQL (django.db.backends.postgresql).")

# Persistent Media Object Storage (Cloudinary) & WhiteNoise Static Files
# Only include explicit credential keys when individual env vars are set; otherwise
# omit them so django-cloudinary-storage reads CLOUDINARY_URL without wiping it out.
CLOUDINARY_STORAGE = {
    "SECURE": True,
    "MEDIA_TAG": "helpdesk_media",
}
_cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip()
_cloud_key = os.environ.get("CLOUDINARY_API_KEY", "").strip()
_cloud_secret = os.environ.get("CLOUDINARY_API_SECRET", "").strip()
if _cloud_name and _cloud_key and _cloud_secret:
    CLOUDINARY_STORAGE.update(
        {
            "CLOUD_NAME": _cloud_name,
            "API_KEY": _cloud_key,
            "API_SECRET": _cloud_secret,
        }
    )

STORAGES = {
    "default": {"BACKEND": "config.storage.AutoResourceCloudinaryStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# HTTPS, Proxy, and Cookie Hardening
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SECURE_SSL_REDIRECT = os.environ.get("SECURE_SSL_REDIRECT", "True").lower() == "true"

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

SECURE_HSTS_SECONDS = 31536000  # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

# Email Configuration
_email_host = os.environ.get("EMAIL_HOST", "").strip()
if _email_host:
    EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
    EMAIL_HOST = _email_host
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True").lower() == "true"
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
else:
    EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")

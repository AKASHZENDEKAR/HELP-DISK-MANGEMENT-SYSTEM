"""
Persistent object storage adapter for ticket media attachments on Cloudinary.

`django-cloudinary-storage`'s default `MediaCloudinaryStorage` uses `resource_type='image'`,
which rejects non-image ticket attachments such as PDF, TXT, LOG, and CSV files.
This Storage subclass routes images to `image` and documents/logs to `raw`, while
delaying credential validation until actual storage operations occur so build steps
(`collectstatic`, `migrate`) do not crash before environment variables are evaluated.
"""

import os

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible

RAW_EXTENSIONS = {".pdf", ".txt", ".log", ".csv", ".bin"}


def has_cloudinary_credentials() -> bool:
    """Return True if Cloudinary credentials are configured in settings or env vars."""
    if os.environ.get("CLOUDINARY_URL", "").strip():
        return True
    if (
        os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip()
        and os.environ.get("CLOUDINARY_API_KEY", "").strip()
        and os.environ.get("CLOUDINARY_API_SECRET", "").strip()
    ):
        return True
    cfg = getattr(settings, "CLOUDINARY_STORAGE", {}) or {}
    return bool(cfg.get("CLOUD_NAME") and cfg.get("API_KEY") and cfg.get("API_SECRET"))


def _build_cloudinary_backend(*args, **kwargs):
    if not has_cloudinary_credentials():
        raise ImproperlyConfigured(
            "Cloudinary persistent media storage is required in production. "
            "Set CLOUDINARY_URL or CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET."
        )
    from cloudinary_storage.storage import MediaCloudinaryStorage

    class _DynamicCloudinaryStorage(MediaCloudinaryStorage):
        def _get_resource_type(self, name):
            # Cloudinary keeps extensions on `raw` public_ids (.pdf, .log) and strips them on `image` public_ids.
            # Matching on RAW_EXTENSIONS ensures extensionless saved image public_ids still resolve as `image`.
            _, ext = os.path.splitext(str(name).lower())
            if ext in RAW_EXTENSIONS:
                return "raw"
            return "image"

    return _DynamicCloudinaryStorage(*args, **kwargs)


@deconstructible
class AutoResourceCloudinaryStorage(Storage):
    """Django Storage wrapper delegating persistent media uploads to Cloudinary."""

    def __init__(self, *args, **kwargs):
        self._args = args
        self._kwargs = kwargs
        self._backend = None

    def _get_backend(self):
        if self._backend is None:
            self._backend = _build_cloudinary_backend(*self._args, **self._kwargs)
        return self._backend

    def _open(self, name, mode="rb"):
        return self._get_backend()._open(name, mode=mode)

    def _save(self, name, content):
        return self._get_backend()._save(name, content)

    def delete(self, name):
        return self._get_backend().delete(name)

    def exists(self, name):
        return self._get_backend().exists(name)

    def listdir(self, path):
        return self._get_backend().listdir(path)

    def size(self, name):
        return self._get_backend().size(name)

    def url(self, name):
        return self._get_backend().url(name)

    def get_available_name(self, name, max_length=None):
        return self._get_backend().get_available_name(name, max_length=max_length)

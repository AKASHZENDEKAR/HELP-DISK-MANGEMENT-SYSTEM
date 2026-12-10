import importlib
import os
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import Client, TestCase
from django.urls import reverse

from security.services import sanitize_metadata


class SecurityAndProductionConfigTests(TestCase):
    def test_csrf_protection_rejects_missing_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        resp = csrf_client.post(
            reverse("accounts:user_login"),
            {"identifier": "someone", "password": "Password123!"},
        )
        self.assertEqual(resp.status_code, 403)

    def test_security_headers_and_csp_present(self):
        resp = self.client.get(reverse("dashboard:home"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Content-Security-Policy", resp.headers)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")

    def test_cloudinary_storage_routes_images_and_raw_files(self):
        with patch.dict(os.environ, {"CLOUDINARY_URL": "cloudinary://123456:secret@demo"}, clear=False):
            from config.storage import AutoResourceCloudinaryStorage

            storage = AutoResourceCloudinaryStorage()
            backend = storage._get_backend()
            self.assertEqual(backend._get_resource_type("ticket_attachments/2026/12/a.png"), "image")
            self.assertEqual(backend._get_resource_type("media/ticket_attachments/2026/12/a"), "image")
            self.assertEqual(backend._get_resource_type("ticket_attachments/2026/12/log.pdf"), "raw")
            self.assertEqual(backend._get_resource_type("ticket_attachments/2026/12/error.log"), "raw")

    def test_metadata_redacts_secrets(self):
        cleaned = sanitize_metadata(
            {
                "username": "alice",
                "password": "SuperSecretPassword",
                "openai_api_key": "sk-1234567890abcdef",
                "auth_token": "tok_999",
            }
        )
        self.assertEqual(cleaned["username"], "alice")
        self.assertEqual(cleaned["password"], "[REDACTED]")
        self.assertEqual(cleaned["openai_api_key"], "[REDACTED]")
        self.assertEqual(cleaned["auth_token"], "[REDACTED]")

    def test_production_settings_reject_sqlite_and_missing_secret(self):
        import sys

        def _load_prod():
            sys.modules.pop("config.settings.production", None)
            return importlib.import_module("config.settings.production")

        # Missing / short SECRET_KEY must raise ImproperlyConfigured
        with patch.dict(
            os.environ,
            {
                "SECRET_KEY": "dev-too-short",
                "DATABASE_URL": "postgresql://user:pass@localhost/db",
                "ALLOWED_HOSTS": "helpdesk-ai.onrender.com",
            },
            clear=False,
        ):
            with self.assertRaises(ImproperlyConfigured):
                _load_prod()

        # SQLite DATABASE_URL must raise ImproperlyConfigured in production
        with patch.dict(
            os.environ,
            {
                "SECRET_KEY": "a-very-strong-production-secret-key-with-more-than-32-chars",
                "DATABASE_URL": "sqlite:///db.sqlite3",
                "ALLOWED_HOSTS": "helpdesk-ai.onrender.com",
            },
            clear=False,
        ):
            with self.assertRaises(ImproperlyConfigured):
                _load_prod()

        # Valid Render internal PostgreSQL URL configuration loads cleanly with CLOUDINARY_URL only
        with patch.dict(
            os.environ,
            {
                "SECRET_KEY": "a-very-strong-production-secret-key-with-more-than-32-chars",
                "DATABASE_URL": "postgresql://helpdesk_user:strongpass@dpg-abc123-a/helpdesk_db",
                "ALLOWED_HOSTS": ".onrender.com",
                "CLOUDINARY_URL": "cloudinary://123456:secret@demo",
            },
            clear=False,
        ):
            reloaded = _load_prod()
            self.assertFalse(reloaded.DEBUG)
            self.assertEqual(reloaded.DATABASES["default"]["ENGINE"], "django.db.backends.postgresql")
            self.assertEqual(reloaded.STORAGES["default"]["BACKEND"], "config.storage.AutoResourceCloudinaryStorage")
            self.assertEqual(reloaded.STORAGES["staticfiles"]["BACKEND"], "whitenoise.storage.CompressedManifestStaticFilesStorage")
            self.assertNotIn("CLOUD_NAME", reloaded.CLOUDINARY_STORAGE)
            self.assertNotIn("API_KEY", reloaded.CLOUDINARY_STORAGE)
            self.assertNotIn("API_SECRET", reloaded.CLOUDINARY_STORAGE)
            self.assertTrue(reloaded.SESSION_COOKIE_SECURE)
            self.assertTrue(reloaded.CSRF_COOKIE_SECURE)
            self.assertTrue(reloaded.SECURE_SSL_REDIRECT)
            self.assertEqual(reloaded.SESSION_COOKIE_AGE, 3600)
            self.assertTrue(reloaded.SESSION_SAVE_EVERY_REQUEST)

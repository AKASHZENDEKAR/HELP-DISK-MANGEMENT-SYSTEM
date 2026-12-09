from django.apps import AppConfig
from django.core import checks


class SecurityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "security"
    verbose_name = "Security Monitoring & Rate Limiting"

    def ready(self):
        # Register auth/lockout signal receivers and deployment checks.
        import security.signals  # noqa: F401
        checks.register(check_production_object_storage, checks.Tags.files, deploy=True)


def check_production_object_storage(app_configs, **kwargs):
    """Warn during `manage.py check --deploy` if Cloudinary persistent media storage is unconfigured."""
    from django.conf import settings
    from config.storage import has_cloudinary_credentials

    errors = []
    if not settings.DEBUG and not has_cloudinary_credentials():
        errors.append(
            checks.Warning(
                "Cloudinary persistent media storage credentials are not configured.",
                hint="Set CLOUDINARY_URL or CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET.",
                id="security.W001",
            )
        )
    return errors

from django.contrib import admin

from security.models import RateLimitBucket, SecurityLog


@admin.register(SecurityLog)
class SecurityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "severity", "event_type", "actor_username", "ip_address", "path")
    list_filter = ("severity", "event_type", "created_at")
    search_fields = ("actor_username", "description", "ip_address", "path")
    readonly_fields = (
        "actor",
        "actor_username",
        "event_type",
        "severity",
        "ip_address",
        "user_agent",
        "path",
        "description",
        "metadata",
        "created_at",
    )

    def has_add_permission(self, request):
        return False


@admin.register(RateLimitBucket)
class RateLimitBucketAdmin(admin.ModelAdmin):
    list_display = ("key", "count", "window_start")
    search_fields = ("key",)

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from accounts.models import SupportAgentProfile, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "department", "is_active", "is_staff", "date_joined")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "email", "first_name", "last_name", "department")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("HelpDesk Role & Organization", {"fields": ("role", "department", "phone", "job_title")}),
    )


@admin.register(SupportAgentProfile)
class SupportAgentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "specialty", "is_available", "max_active_tickets", "created_at")
    list_filter = ("is_available",)
    search_fields = ("user__username", "user__email", "specialty")

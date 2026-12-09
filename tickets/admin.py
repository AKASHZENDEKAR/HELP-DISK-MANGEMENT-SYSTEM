from django.contrib import admin

from tickets.models import (
    AIAnalysis,
    Feedback,
    Ticket,
    TicketAttachment,
    TicketCategory,
    TicketComment,
    TicketHistory,
)


@admin.register(TicketCategory)
class TicketCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "default_department", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("ticket_number", "title", "category", "priority", "status", "created_by", "assigned_agent", "created_at")
    list_filter = ("status", "priority", "category", "created_at")
    search_fields = ("ticket_number", "title", "description", "created_by__username")


admin.site.register(TicketAttachment)
admin.site.register(TicketComment)
admin.site.register(TicketHistory)
admin.site.register(AIAnalysis)
admin.site.register(Feedback)

from django.contrib import admin

from chatbot.models import ChatMessage


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("user", "sender", "suggested_category", "engine_used", "created_at")
    list_filter = ("sender", "engine_used", "created_at")
    search_fields = ("user__username", "content")

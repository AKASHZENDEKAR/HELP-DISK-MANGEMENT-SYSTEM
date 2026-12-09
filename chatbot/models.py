"""User-scoped AI Chatbot conversation history model."""

from django.conf import settings
from django.db import models


class ChatMessage(models.Model):
    """Stores private AI Assistant messages scoped strictly to the owning user."""

    class SenderRole(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "AI Assistant"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )
    sender = models.CharField(max_length=15, choices=SenderRole.choices)
    content = models.TextField()
    suggested_category = models.CharField(max_length=100, blank=True)
    engine_used = models.CharField(max_length=30, default="rule_based")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.user.username} ({self.sender}): {self.content[:40]}"

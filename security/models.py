"""
Security models: persistent audit logs and atomic API rate-limit buckets.
"""

from django.conf import settings
from django.db import models


class SecurityLog(models.Model):
    """Stores security-relevant authentication, authorization, and administrative audit events."""

    class EventType(models.TextChoices):
        LOGIN_SUCCESS = "LOGIN_SUCCESS", "Login Success"
        LOGIN_FAILED = "LOGIN_FAILED", "Login Failed"
        LOGIN_LOCKED = "LOGIN_LOCKED", "Account/IP Locked (Brute Force)"
        LOGIN_ROLE_MISMATCH = "LOGIN_ROLE_MISMATCH", "Login Portal Role Mismatch"
        LOGOUT = "LOGOUT", "Logout"
        USER_REGISTERED = "USER_REGISTERED", "User Registered"
        ACCOUNT_UPDATED = "ACCOUNT_UPDATED", "Account Updated"
        AGENT_CREATED = "AGENT_CREATED", "Support Agent Created"
        TICKET_ASSIGNED = "TICKET_ASSIGNED", "Ticket Assignment Changed"
        TICKET_STATUS_CHANGED = "TICKET_STATUS_CHANGED", "Ticket Status Changed"
        PERMISSION_DENIED = "PERMISSION_DENIED", "Unauthorized Access Blocked"
        RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED", "API Rate Limit Exceeded"
        INVALID_FILE_UPLOAD = "INVALID_FILE_UPLOAD", "Invalid File Upload Rejected"
        ADMIN_ACTION = "ADMIN_ACTION", "Administrative Action"
        AI_PROMPT_BLOCKED = "AI_PROMPT_BLOCKED", "AI Prompt Injection Blocked"

    class Severity(models.TextChoices):
        INFO = "INFO", "Info"
        WARNING = "WARNING", "Warning"
        CRITICAL = "CRITICAL", "Critical"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="security_logs",
    )
    actor_username = models.CharField(max_length=150, blank=True, db_index=True)
    event_type = models.CharField(max_length=40, choices=EventType.choices, db_index=True)
    severity = models.CharField(max_length=15, choices=Severity.choices, default=Severity.INFO, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    path = models.CharField(max_length=255, blank=True)
    description = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event_type", "created_at"]),
            models.Index(fields=["severity", "created_at"]),
        ]

    def __str__(self) -> str:
        actor_label = self.actor_username or "anonymous"
        return f"[{self.severity}] {self.event_type} by {actor_label} at {self.created_at:%Y-%m-%d %H:%M}"


class RateLimitBucket(models.Model):
    """Database-backed sliding/fixed window counter shared safely across Gunicorn workers."""

    key = models.CharField(max_length=255, unique=True, db_index=True)
    count = models.PositiveIntegerField(default=0)
    window_start = models.DateTimeField()

    class Meta:
        verbose_name = "Rate Limit Bucket"
        verbose_name_plural = "Rate Limit Buckets"

    def __str__(self) -> str:
        return f"{self.key}: {self.count}"

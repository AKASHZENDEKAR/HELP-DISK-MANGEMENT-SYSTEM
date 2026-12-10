"""
Core Help Desk database models using Django ORM and PostgreSQL-friendly indexes.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from django.utils.text import slugify

from tickets.validators import safe_attachment_upload_path, validate_uploaded_file


class TicketCategory(models.Model):
    """Support ticket category managed by administrators."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    default_department = models.CharField(max_length=100, default="General IT Support")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Ticket Category"
        verbose_name_plural = "Ticket Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Ticket(models.Model):
    """Support ticket with lifecycle tracking, unique HD-YYYY-NNNN identifier, and RBAC ownership."""

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        WAITING_FOR_USER = "WAITING_FOR_USER", "Waiting for User"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"

    ticket_number = models.CharField(max_length=24, unique=True, editable=False, db_index=True)
    title = models.CharField(max_length=200)
    description = models.TextField()
    category = models.ForeignKey(TicketCategory, on_delete=models.PROTECT, related_name="tickets")
    priority = models.CharField(max_length=15, choices=Priority.choices, default=Priority.MEDIUM, db_index=True)
    ai_suggested_priority = models.CharField(max_length=15, choices=Priority.choices, blank=True)
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.OPEN, db_index=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_tickets",
    )
    assigned_agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_tickets",
        limit_choices_to={"role": "AGENT"},
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    reopen_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "priority"]),
            models.Index(fields=["created_by", "status"]),
            models.Index(fields=["assigned_agent", "status"]),
        ]

    @classmethod
    def generate_ticket_number(cls) -> str:
        year = timezone.now().year
        prefix = f"HD-{year}-"
        latest = (
            cls.objects.select_for_update()
            .filter(ticket_number__startswith=prefix)
            .order_by("-ticket_number")
            .values_list("ticket_number", flat=True)
            .first()
        )
        next_seq = 1
        if latest:
            try:
                next_seq = int(latest.split("-")[-1]) + 1
            except (ValueError, IndexError):
                next_seq = cls.objects.filter(ticket_number__startswith=prefix).count() + 1
        return f"{prefix}{next_seq:04d}"

    def save(self, *args, **kwargs):
        if not self.ticket_number:
            for attempt in range(5):
                try:
                    with transaction.atomic():
                        self.ticket_number = self.generate_ticket_number()
                        super().save(*args, **kwargs)
                    return
                except IntegrityError:
                    self.ticket_number = ""
                    if attempt == 4:
                        raise
            return
        super().save(*args, **kwargs)

    @property
    def can_reopen(self) -> bool:
        return self.status in {self.Status.RESOLVED, self.Status.CLOSED} and self.reopen_count < 3

    @property
    def resolution_hours(self) -> float | None:
        if not self.resolved_at:
            return None
        delta = self.resolved_at - self.created_at
        return round(max(delta.total_seconds(), 0) / 3600.0, 2)

    def __str__(self) -> str:
        return f"{self.ticket_number}: {self.title}"


class TicketAttachment(models.Model):
    """Validated file attachments uploaded to tickets (stored in Cloudinary in production)."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="attachments")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    file = models.FileField(upload_to=safe_attachment_upload_path, validators=[validate_uploaded_file])
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField(default=0)
    content_type = models.CharField(max_length=100, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.ticket.ticket_number})"


class TicketComment(models.Model):
    """Conversation thread entries between users, agents, and admins."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ticket_comments")
    body = models.TextField()
    is_internal = models.BooleanField(
        default=False,
        help_text="Internal notes are visible only to Support Agents and Administrators.",
    )
    is_ai_assisted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Comment by {self.author.username} on {self.ticket.ticket_number}"


class TicketHistory(models.Model):
    """Immutable audit trail of ticket lifecycle transitions and assignments."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="history")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100)
    field_name = models.CharField(max_length=50, blank=True)
    old_value = models.CharField(max_length=255, blank=True)
    new_value = models.CharField(max_length=255, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Ticket History"

    def __str__(self) -> str:
        return f"{self.ticket.ticket_number} — {self.action}"


class AIAnalysis(models.Model):
    """Persisted AI classification, priority, sentiment, and response guidance per ticket."""

    class Sentiment(models.TextChoices):
        POSITIVE = "Positive", "Positive"
        NEUTRAL = "Neutral", "Neutral"
        NEGATIVE = "Negative", "Negative"

    ticket = models.OneToOneField(Ticket, on_delete=models.CASCADE, related_name="ai_analysis")
    suggested_category = models.CharField(max_length=100, blank=True)
    suggested_department = models.CharField(max_length=100, blank=True)
    suggested_priority = models.CharField(max_length=15, choices=Ticket.Priority.choices, default=Ticket.Priority.MEDIUM)
    sentiment = models.CharField(max_length=15, choices=Sentiment.choices, default=Sentiment.NEUTRAL)
    summary = models.TextField(blank=True)
    recommended_steps = models.JSONField(default=list, blank=True)
    suggested_agent_response = models.TextField(blank=True)
    engine_used = models.CharField(max_length=40, default="rule_based")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"AIAnalysis({self.ticket.ticket_number}, {self.engine_used})"


class Feedback(models.Model):
    """Customer satisfaction rating and feedback on resolved/closed tickets."""

    ticket = models.OneToOneField(Ticket, on_delete=models.CASCADE, related_name="feedback")
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ticket_feedbacks",
    )
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.ticket.ticket_number} — {self.rating}/5"

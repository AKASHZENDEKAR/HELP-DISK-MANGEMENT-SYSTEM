"""
User and Support Agent models with strict server-side role definitions.

Three distinct roles are enforced across views and APIs:
- ADMIN: Full platform administration, user/agent management, reporting, and security auditing.
- USER: Employees or customers who submit tickets, view AI recommendations, and track resolutions.
- AGENT: Support engineers who investigate, respond to, and resolve assigned tickets.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model adding role-based access control and organizational profile fields."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrator"
        USER = "USER", "Employee / Customer"
        AGENT = "AGENT", "Support Agent"

    email = models.EmailField("email address", unique=True)
    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.USER,
        db_index=True,
        help_text="Server-enforced access role (never accepted from public registration forms).",
    )
    department = models.CharField(max_length=100, blank=True, default="General")
    phone = models.CharField(max_length=25, blank=True)
    job_title = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date_joined"]
        indexes = [
            models.Index(fields=["role", "is_active"]),
        ]

    def save(self, *args, **kwargs):
        # Ensure Django superusers always hold the ADMIN role.
        if self.is_superuser:
            self.role = self.Role.ADMIN
            self.is_staff = True
        elif self.role == self.Role.ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN

    @property
    def is_agent_role(self) -> bool:
        return self.role == self.Role.AGENT

    @property
    def is_user_role(self) -> bool:
        return self.role == self.Role.USER

    @property
    def display_name(self) -> str:
        full_name = self.get_full_name().strip()
        return full_name or self.username

    @property
    def dashboard_url_name(self) -> str:
        if self.role == self.Role.ADMIN:
            return "dashboard:admin_dashboard"
        if self.role == self.Role.AGENT:
            return "dashboard:agent_dashboard"
        return "dashboard:user_dashboard"

    def __str__(self) -> str:
        return f"{self.display_name} ({self.get_role_display()})"


class SupportAgentProfile(models.Model):
    """Extended operational profile for Support Agents."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="agent_profile",
    )
    specialty = models.CharField(max_length=120, default="General IT Support")
    is_available = models.BooleanField(default=True, db_index=True)
    max_active_tickets = models.PositiveIntegerField(default=15)
    bio = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["user__username"]

    def __str__(self) -> str:
        status = "Available" if self.is_available else "Busy"
        return f"{self.user.display_name} — {self.specialty} ({status})"

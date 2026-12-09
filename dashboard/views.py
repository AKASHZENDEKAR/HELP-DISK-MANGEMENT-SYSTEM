"""
Views for Public Landing Page, Role Dashboards, and Admin Management Consoles.

Every statistic, chart dataset, and table row is queried directly from Django ORM / PostgreSQL.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import connections, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, agent_required, user_required
from accounts.forms import CreateAgentForm
from accounts.models import SupportAgentProfile, User
from chatbot.ai_chatbot import SUGGESTED_QUESTIONS
from config.storage import has_cloudinary_credentials
from django.conf import settings
from notifications.models import Notification
from security.models import SecurityLog
from security.services import log_security_event
from tickets.forms import TicketAssignForm, TicketCategoryForm
from tickets.models import AIAnalysis, Ticket, TicketCategory, TicketComment, TicketHistory
from tickets.views import _apply_ticket_filters


def home_view(request):
    """Public SaaS landing page for HELPDESK AI."""
    return render(request, "home.html")


def health_check_view(request):
    """Render health check verifying application and database connectivity."""
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return JsonResponse({"status": "ok", "database": "connected"}, status=200)
    except Exception:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)


@login_required
def dashboard_redirect_view(request):
    """Route authenticated user to their server-verified role dashboard."""
    return redirect(request.user.dashboard_url_name)


# ---------------------------------------------------------------------------
# 1. ADMIN DASHBOARD & MANAGEMENT PAGES
# ---------------------------------------------------------------------------

@admin_required
def admin_dashboard_view(request):
    """Admin command center with real PostgreSQL metrics and 5 Chart.js charts."""
    stats = Ticket.objects.aggregate(
        total_tickets=Count("id"),
        open_tickets=Count("id", filter=Q(status=Ticket.Status.OPEN)),
        in_progress_tickets=Count("id", filter=Q(status=Ticket.Status.IN_PROGRESS)),
        resolved_tickets=Count("id", filter=Q(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])),
        critical_tickets=Count(
            "id",
            filter=Q(priority=Ticket.Priority.CRITICAL) & ~Q(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]),
        ),
    )
    total_users = User.objects.filter(role=User.Role.USER).count()
    total_agents = User.objects.filter(role=User.Role.AGENT).count()

    # 1. Status Distribution
    status_counts = {
        label: Ticket.objects.filter(status=code).count()
        for code, label in Ticket.Status.choices
    }

    # 2. Priority Distribution
    priority_counts = {
        label: Ticket.objects.filter(priority=code).count()
        for code, label in Ticket.Priority.choices
    }

    # 3. Monthly Ticket Trends
    monthly_qs = (
        Ticket.objects.annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(total=Count("id"))
        .order_by("month")
    )
    monthly_labels = [row["month"].strftime("%b %Y") for row in monthly_qs if row["month"]]
    monthly_values = [row["total"] for row in monthly_qs if row["month"]]

    # 4. Category Distribution
    category_qs = (
        TicketCategory.objects.annotate(total=Count("tickets"))
        .order_by("-total", "name")
    )
    category_labels = [c.name for c in category_qs]
    category_values = [c.total for c in category_qs]

    # 5. Agent Performance
    agents_qs = (
        User.objects.filter(role=User.Role.AGENT)
        .annotate(
            assigned_total=Count("assigned_tickets"),
            resolved_total=Count(
                "assigned_tickets",
                filter=Q(assigned_tickets__status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]),
            ),
        )
        .order_by("-resolved_total", "username")[:8]
    )
    agent_labels = [a.display_name for a in agents_qs]
    agent_assigned = [a.assigned_total for a in agents_qs]
    agent_resolved = [a.resolved_total for a in agents_qs]

    chart_payload = {
        "status": {"labels": list(status_counts.keys()), "values": list(status_counts.values())},
        "priority": {"labels": list(priority_counts.keys()), "values": list(priority_counts.values())},
        "monthly": {"labels": monthly_labels or ["Current"], "values": monthly_values or [0]},
        "category": {"labels": category_labels, "values": category_values},
        "agent": {"labels": agent_labels, "assigned": agent_assigned, "resolved": agent_resolved},
    }

    recent_tickets = Ticket.objects.select_related("category", "created_by", "assigned_agent")[:8]
    latest_activities = TicketHistory.objects.select_related("ticket", "actor")[:8]
    critical_alerts = (
        Ticket.objects.filter(priority=Ticket.Priority.CRITICAL)
        .exclude(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])
        .select_related("created_by", "assigned_agent")[:6]
    )
    recent_registrations = User.objects.filter(role=User.Role.USER).order_by("-date_joined")[:5]
    agent_availability = (
        SupportAgentProfile.objects.select_related("user")
        .annotate(
            active_count=Count(
                "user__assigned_tickets",
                filter=~Q(user__assigned_tickets__status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]),
            )
        )
        .order_by("-is_available", "user__username")
    )

    return render(
        request,
        "admin/dashboard.html",
        {
            "stats": {**stats, "total_users": total_users, "total_agents": total_agents},
            "chart_payload": chart_payload,
            "recent_tickets": recent_tickets,
            "latest_activities": latest_activities,
            "critical_alerts": critical_alerts,
            "recent_registrations": recent_registrations,
            "agent_availability": agent_availability,
        },
    )


@admin_required
def admin_users_view(request):
    """Manage user accounts (search, activate/deactivate, update department)."""
    if request.method == "POST":
        user_id = request.POST.get("user_id")
        action = request.POST.get("action")
        target = get_object_or_404(User, pk=user_id)
        if action == "toggle_active":
            if target.pk == request.user.pk:
                messages.warning(request, "You cannot deactivate your own active administrator account.")
            else:
                target.is_active = not target.is_active
                target.save(update_fields=["is_active"])
                log_security_event(
                    event_type=SecurityLog.EventType.ACCOUNT_UPDATED,
                    severity=SecurityLog.Severity.WARNING,
                    request=request,
                    actor=request.user,
                    description=f"Admin '{request.user.username}' set is_active={target.is_active} for '{target.username}'.",
                )
                messages.success(request, f"Updated account status for {target.username}.")
        elif action == "update_department":
            new_dept = (request.POST.get("department") or "General").strip()[:100]
            target.department = new_dept
            target.save(update_fields=["department"])
            messages.success(request, f"Updated department for {target.username}.")
        return redirect("dashboard:admin_users")

    q = request.GET.get("q", "").strip()
    role_filter = request.GET.get("role", "").strip()
    users = User.objects.all().order_by("-date_joined")
    if q:
        users = users.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    if role_filter:
        users = users.filter(role=role_filter)

    return render(
        request,
        "admin/users.html",
        {
            "users_list": users[:100],
            "q": q,
            "role_filter": role_filter,
            "role_choices": User.Role.choices,
        },
    )


@admin_required
def admin_agents_view(request):
    """Create and manage Support Agents (Agents can never self-register publicly)."""
    if request.method == "POST":
        action = request.POST.get("action", "create_agent")
        if action == "toggle_availability":
            profile_id = request.POST.get("profile_id")
            profile = get_object_or_404(SupportAgentProfile, pk=profile_id)
            profile.is_available = not profile.is_available
            profile.save(update_fields=["is_available"])
            messages.success(request, f"Updated availability for {profile.user.display_name}.")
            return redirect("dashboard:admin_agents")

        form = CreateAgentForm(request.POST)
        if form.is_valid():
            agent_user = form.save()
            log_security_event(
                event_type=SecurityLog.EventType.AGENT_CREATED,
                severity=SecurityLog.Severity.INFO,
                request=request,
                actor=request.user,
                description=f"Admin '{request.user.username}' created Support Agent '{agent_user.username}'.",
            )
            messages.success(request, f"Support Agent '{agent_user.display_name}' created successfully.")
            return redirect("dashboard:admin_agents")
    else:
        form = CreateAgentForm()

    agents = (
        SupportAgentProfile.objects.select_related("user")
        .annotate(
            active_tickets=Count(
                "user__assigned_tickets",
                filter=~Q(user__assigned_tickets__status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]),
            ),
            resolved_tickets=Count(
                "user__assigned_tickets",
                filter=Q(user__assigned_tickets__status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]),
            ),
        )
        .order_by("user__username")
    )
    return render(request, "admin/agents.html", {"form": form, "agents": agents})


@admin_required
def admin_tickets_view(request):
    """All Tickets & Assign Tickets view for administrators."""
    qs = Ticket.objects.select_related("category", "created_by", "assigned_agent")
    unassigned_only = request.GET.get("unassigned") == "1"
    if unassigned_only:
        qs = qs.filter(assigned_agent__isnull=True)
    ctx = _apply_ticket_filters(request, qs)
    ctx["unassigned_only"] = unassigned_only
    ctx["agents"] = User.objects.filter(role=User.Role.AGENT, is_active=True).order_by("username")
    return render(request, "admin/tickets.html", ctx)


@admin_required
def admin_categories_view(request):
    """Manage Ticket Categories."""
    if request.method == "POST":
        action = request.POST.get("action", "create")
        if action == "toggle":
            cat = get_object_or_404(TicketCategory, pk=request.POST.get("category_id"))
            cat.is_active = not cat.is_active
            cat.save(update_fields=["is_active"])
            messages.success(request, f"Category '{cat.name}' is now {'Active' if cat.is_active else 'Inactive'}.")
            return redirect("dashboard:admin_categories")

        form = TicketCategoryForm(request.POST)
        if form.is_valid():
            cat = form.save()
            log_security_event(
                event_type=SecurityLog.EventType.ADMIN_ACTION,
                severity=SecurityLog.Severity.INFO,
                request=request,
                actor=request.user,
                description=f"Admin '{request.user.username}' created ticket category '{cat.name}'.",
            )
            messages.success(request, f"Category '{cat.name}' added.")
            return redirect("dashboard:admin_categories")
    else:
        form = TicketCategoryForm()

    categories = TicketCategory.objects.annotate(ticket_count=Count("tickets")).order_by("name")
    return render(request, "admin/categories.html", {"form": form, "categories": categories})


@admin_required
def admin_ai_insights_view(request):
    """AI Insights dashboard showing real sentiment, engine usage, and classification trends."""
    analyses = AIAnalysis.objects.select_related("ticket", "ticket__category").order_by("-created_at")
    sentiment_counts = {
        s: AIAnalysis.objects.filter(sentiment=s).count()
        for s in ["Positive", "Neutral", "Negative"]
    }
    engine_counts = {
        "openai": AIAnalysis.objects.filter(engine_used="openai").count(),
        "rule_based": AIAnalysis.objects.filter(engine_used="rule_based").count(),
    }
    chart_data = {
        "sentiment": {"labels": list(sentiment_counts.keys()), "values": list(sentiment_counts.values())},
        "engine": {"labels": ["OpenAI", "Rule-Based"], "values": [engine_counts["openai"], engine_counts["rule_based"]]},
    }
    return render(
        request,
        "admin/ai_insights.html",
        {
            "analyses": analyses[:30],
            "sentiment_counts": sentiment_counts,
            "engine_counts": engine_counts,
            "chart_data": chart_data,
            "openai_configured": bool(settings.OPENAI_API_KEY),
            "openai_model": settings.OPENAI_MODEL,
        },
    )


@admin_required
def admin_settings_view(request):
    """Read-only environment & security configuration health status (never prints secret values)."""
    db_engine = settings.DATABASES["default"].get("ENGINE", "")
    storage_backend = settings.STORAGES.get("default", {}).get("BACKEND", "")
    static_backend = settings.STORAGES.get("staticfiles", {}).get("BACKEND", "")
    return render(
        request,
        "admin/settings.html",
        {
            "debug_mode": settings.DEBUG,
            "is_postgres": "postgresql" in db_engine,
            "db_engine_label": "PostgreSQL" if "postgresql" in db_engine else "SQLite (Local Development)",
            "storage_backend": storage_backend,
            "static_backend": static_backend,
            "cloudinary_ready": has_cloudinary_credentials(),
            "openai_ready": bool(settings.OPENAI_API_KEY),
            "openai_model": settings.OPENAI_MODEL,
            "axes_enabled": getattr(settings, "AXES_ENABLED", False),
            "axes_limit": getattr(settings, "AXES_FAILURE_LIMIT", 5),
        },
    )


# ---------------------------------------------------------------------------
# 2. USER DASHBOARD
# ---------------------------------------------------------------------------

@user_required
def user_dashboard_view(request):
    """Employee / Customer dashboard with Smart Recommendations and personal ticket tracking."""
    my_qs = Ticket.objects.filter(created_by=request.user)
    stats = my_qs.aggregate(
        total=Count("id"),
        open=Count("id", filter=Q(status__in=[Ticket.Status.OPEN, Ticket.Status.ASSIGNED])),
        in_progress=Count("id", filter=Q(status__in=[Ticket.Status.IN_PROGRESS, Ticket.Status.WAITING_FOR_USER])),
        resolved=Count("id", filter=Q(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])),
    )
    recent_tickets = my_qs.select_related("category", "assigned_agent")[:6]
    notifications = Notification.objects.filter(recipient=request.user)[:5]

    status_chart = {
        "labels": [label for _, label in Ticket.Status.choices],
        "values": [my_qs.filter(status=code).count() for code, _ in Ticket.Status.choices],
    }

    return render(
        request,
        "user/dashboard.html",
        {
            "stats": stats,
            "recent_tickets": recent_tickets,
            "notifications": notifications,
            "status_chart": status_chart,
            "suggested_questions": SUGGESTED_QUESTIONS,
        },
    )


# ---------------------------------------------------------------------------
# 3. SUPPORT AGENT DASHBOARD
# ---------------------------------------------------------------------------

@agent_required
def agent_dashboard_view(request):
    """Support Agent Workspace scoped strictly to tickets assigned to the current agent."""
    assigned_qs = Ticket.objects.filter(assigned_agent=request.user)
    stats = assigned_qs.aggregate(
        total=Count("id"),
        new_tickets=Count("id", filter=Q(status=Ticket.Status.ASSIGNED)),
        in_progress=Count("id", filter=Q(status=Ticket.Status.IN_PROGRESS)),
        high_priority=Count(
            "id",
            filter=Q(priority__in=[Ticket.Priority.HIGH, Ticket.Priority.CRITICAL])
            & ~Q(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]),
        ),
        resolved=Count("id", filter=Q(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])),
    )

    my_tickets = assigned_qs.select_related("category", "created_by").order_by("-updated_at")[:8]
    critical_issues = (
        assigned_qs.filter(priority__in=[Ticket.Priority.HIGH, Ticket.Priority.CRITICAL])
        .exclude(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])
        .select_related("category", "created_by")[:5]
    )
    recent_user_messages = (
        TicketComment.objects.filter(
            ticket__assigned_agent=request.user,
            is_internal=False,
            author__role=User.Role.USER,
        )
        .select_related("ticket", "author")
        .order_by("-created_at")[:5]
    )
    resolution_history = (
        assigned_qs.filter(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])
        .select_related("category", "created_by")
        .order_by("-resolved_at", "-updated_at")[:5]
    )
    agent_profile, _ = SupportAgentProfile.objects.get_or_create(user=request.user)

    return render(
        request,
        "agent/dashboard.html",
        {
            "stats": stats,
            "my_tickets": my_tickets,
            "critical_issues": critical_issues,
            "recent_user_messages": recent_user_messages,
            "resolution_history": resolution_history,
            "agent_profile": agent_profile,
        },
    )


@agent_required
@require_POST
def toggle_agent_availability_view(request):
    profile, _ = SupportAgentProfile.objects.get_or_create(user=request.user)
    profile.is_available = not profile.is_available
    profile.save(update_fields=["is_available"])
    messages.success(request, f"Availability updated to {'Available' if profile.is_available else 'Unavailable'}.")
    return redirect("dashboard:agent_dashboard")

"""Admin Security Logs viewer."""

from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import render

from accounts.decorators import admin_required
from security.models import SecurityLog


@admin_required
def security_logs_view(request):
    """Display filterable audit logs for administrators only."""
    qs = SecurityLog.objects.select_related("actor").all()

    event_type = request.GET.get("event_type", "").strip()
    severity = request.GET.get("severity", "").strip()
    query = request.GET.get("q", "").strip()

    if event_type:
        qs = qs.filter(event_type=event_type)
    if severity:
        qs = qs.filter(severity=severity)
    if query:
        qs = qs.filter(
            Q(actor_username__icontains=query)
            | Q(description__icontains=query)
            | Q(ip_address__icontains=query)
            | Q(path__icontains=query)
        )

    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    summary = SecurityLog.objects.aggregate(
        total=Count("id"),
        warnings=Count("id", filter=Q(severity=SecurityLog.Severity.WARNING)),
        critical=Count("id", filter=Q(severity=SecurityLog.Severity.CRITICAL)),
        failed_logins=Count("id", filter=Q(event_type=SecurityLog.EventType.LOGIN_FAILED)),
    )

    return render(
        request,
        "admin/security_logs.html",
        {
            "page_obj": page_obj,
            "logs": page_obj.object_list,
            "summary": summary,
            "event_choices": SecurityLog.EventType.choices,
            "severity_choices": SecurityLog.Severity.choices,
            "selected_event": event_type,
            "selected_severity": severity,
            "query": query,
        },
    )

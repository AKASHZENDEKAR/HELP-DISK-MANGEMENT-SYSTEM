"""Admin Reports & Analytics views backed by real PostgreSQL / ORM queries and Chart.js."""

import csv
from datetime import datetime

from django.db.models import Avg, Count
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.dateparse import parse_date

from accounts.decorators import admin_required
from accounts.models import User
from tickets.models import Feedback, Ticket


def _filtered_tickets_by_date(request):
    qs = Ticket.objects.select_related("category", "created_by", "assigned_agent")
    start_str = request.GET.get("start_date", "").strip()
    end_str = request.GET.get("end_date", "").strip()

    start_date = parse_date(start_str) if start_str else None
    end_date = parse_date(end_str) if end_str else None

    if start_date:
        qs = qs.filter(created_at__date__gte=start_date)
    if end_date:
        qs = qs.filter(created_at__date__lte=end_date)

    return qs, start_str, end_str


@admin_required
def reports_dashboard_view(request):
    """Render comprehensive analytics & CSV-exportable reports for administrators."""
    qs, start_str, end_str = _filtered_tickets_by_date(request)

    total_tickets = qs.count()
    open_tickets = qs.filter(status__in=[Ticket.Status.OPEN, Ticket.Status.ASSIGNED, Ticket.Status.IN_PROGRESS, Ticket.Status.WAITING_FOR_USER]).count()
    resolved_tickets = qs.filter(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]).count()

    resolved_pairs = qs.filter(resolved_at__isnull=False).values_list("created_at", "resolved_at")
    durations = [
        max((resolved_at - created_at).total_seconds(), 0) / 3600.0
        for created_at, resolved_at in resolved_pairs
    ]
    avg_resolution_hours = round(sum(durations) / len(durations), 2) if durations else 0.0

    # Category & Priority Breakdowns
    cat_stats = list(
        qs.values("category__name")
        .annotate(total=Count("id"))
        .order_by("-total", "category__name")
    )
    prio_stats = [
        {"label": label, "total": qs.filter(priority=code).count()}
        for code, label in Ticket.Priority.choices
    ]

    # Monthly Breakdown
    monthly_qs = (
        qs.annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(total=Count("id"))
        .order_by("month")
    )
    monthly_labels = [r["month"].strftime("%b %Y") for r in monthly_qs if r["month"]]
    monthly_values = [r["total"] for r in monthly_qs if r["month"]]

    # Agent Performance
    agents = User.objects.filter(role=User.Role.AGENT).order_by("username")
    agent_rows = []
    for agent in agents:
        agent_qs = qs.filter(assigned_agent=agent)
        assigned_cnt = agent_qs.count()
        resolved_cnt = agent_qs.filter(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]).count()
        rate = round((resolved_cnt / assigned_cnt) * 100, 1) if assigned_cnt else 0.0
        agent_rows.append(
            {
                "name": agent.display_name,
                "assigned": assigned_cnt,
                "resolved": resolved_cnt,
                "rate": rate,
            }
        )

    # Feedback Metrics
    feedback_qs = Feedback.objects.filter(ticket__in=qs).select_related("ticket", "submitted_by")
    avg_rating = feedback_qs.aggregate(avg=Avg("rating"))["avg"]
    avg_rating = round(avg_rating, 2) if avg_rating is not None else None

    chart_payload = {
        "category": {
            "labels": [c["category__name"] for c in cat_stats] or ["No Data"],
            "values": [c["total"] for c in cat_stats] or [0],
        },
        "priority": {
            "labels": [p["label"] for p in prio_stats],
            "values": [p["total"] for p in prio_stats],
        },
        "monthly": {
            "labels": monthly_labels or [datetime.now().strftime("%b %Y")],
            "values": monthly_values or [0],
        },
        "agent": {
            "labels": [a["name"] for a in agent_rows] or ["No Agents"],
            "assigned": [a["assigned"] for a in agent_rows] or [0],
            "resolved": [a["resolved"] for a in agent_rows] or [0],
        },
    }

    return render(
        request,
        "admin/reports.html",
        {
            "start_date": start_str,
            "end_date": end_str,
            "summary": {
                "total": total_tickets,
                "open": open_tickets,
                "resolved": resolved_tickets,
                "avg_resolution_hours": avg_resolution_hours,
                "avg_rating": avg_rating,
                "feedback_count": feedback_qs.count(),
            },
            "cat_stats": cat_stats,
            "prio_stats": prio_stats,
            "agent_rows": agent_rows,
            "feedback_list": feedback_qs[:10],
            "chart_payload": chart_payload,
        },
    )


def _csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection in exported CSV cells."""
    text = str(value) if value is not None else ""
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@admin_required
def export_reports_csv_view(request):
    """Export filtered ticket analytics to CSV safely."""
    qs, _, _ = _filtered_tickets_by_date(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="helpdesk_ai_tickets_report.csv"'

    writer = csv.writer(response)
    writer.writerow(["Ticket ID", "Title", "Category", "Priority", "Status", "Created By", "Assigned Agent", "Created At", "Resolved At"])
    for t in qs:
        writer.writerow([
            _csv_safe(t.ticket_number),
            _csv_safe(t.title),
            _csv_safe(t.category.name),
            _csv_safe(t.get_priority_display()),
            _csv_safe(t.get_status_display()),
            _csv_safe(t.created_by.username),
            _csv_safe(t.assigned_agent.username if t.assigned_agent else "Unassigned"),
            t.created_at.strftime("%Y-%m-%d %H:%M"),
            t.resolved_at.strftime("%Y-%m-%d %H:%M") if t.resolved_at else "",
        ])
    return response

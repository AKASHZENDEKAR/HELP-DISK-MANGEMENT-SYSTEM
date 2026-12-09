"""
Ticket Management views and DRF APIs with strict server-side RBAC,
atomic database transactions, history tracking, notifications, and AI integration.
"""

import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from rest_framework import status as drf_status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.decorators import admin_required, user_required
from accounts.models import User
from notifications.services import (
    notify_ticket_assigned,
    notify_ticket_comment,
    notify_ticket_created,
    notify_ticket_priority_changed,
    notify_ticket_status_changed,
)
from security.models import SecurityLog
from security.ratelimit import api_rate_limit
from security.services import log_security_event
from tickets.ai_service import (
    analyze_ticket_content,
    get_smart_recommendations,
    suggest_agent_reply,
    summarize_ticket_thread,
)
from tickets.forms import (
    FeedbackForm,
    TicketAssignForm,
    TicketCommentForm,
    TicketCreateForm,
)
from tickets.models import (
    AIAnalysis,
    Ticket,
    TicketAttachment,
    TicketCategory,
    TicketHistory,
)
from tickets.serializers import SmartRecommendationRequestSerializer, TicketSummarySerializer


def _user_can_access_ticket(user: User, ticket: Ticket) -> bool:
    """Enforce strict row-level RBAC ownership on tickets."""
    if user.is_admin_role:
        return True
    if user.is_user_role:
        return ticket.created_by_id == user.id
    if user.is_agent_role:
        return ticket.assigned_agent_id == user.id
    return False


def _get_authorized_ticket_or_403(request, ticket_number: str):
    """Fetch a ticket and verify current user's authorization, logging violations."""
    ticket = get_object_or_404(
        Ticket.objects.select_related("category", "created_by", "assigned_agent"),
        ticket_number=ticket_number,
    )
    if not _user_can_access_ticket(request.user, ticket):
        log_security_event(
            event_type=SecurityLog.EventType.PERMISSION_DENIED,
            severity=SecurityLog.Severity.WARNING,
            request=request,
            actor=request.user,
            description=(
                f"User '{request.user.username}' ({request.user.role}) attempted unauthorized access "
                f"to ticket {ticket.ticket_number}."
            ),
            metadata={"ticket_number": ticket.ticket_number},
        )
        return None, HttpResponseForbidden(render(request, "errors/403.html").content)
    return ticket, None


def _apply_ticket_filters(request, queryset):
    """Shared search, filter, sort, and pagination helper for ticket list views."""
    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    priority_filter = request.GET.get("priority", "").strip()
    category_filter = request.GET.get("category", "").strip()
    sort_by = request.GET.get("sort", "-created_at").strip()

    allowed_sorts = {"-created_at", "created_at", "-updated_at", "priority", "-priority", "status"}
    if sort_by not in allowed_sorts:
        sort_by = "-created_at"

    if query:
        queryset = queryset.filter(
            Q(ticket_number__icontains=query)
            | Q(title__icontains=query)
            | Q(description__icontains=query)
        )
    if status_filter:
        queryset = queryset.filter(status=status_filter)
    if priority_filter:
        queryset = queryset.filter(priority=priority_filter)
    if category_filter:
        queryset = queryset.filter(category__slug=category_filter)

    queryset = queryset.order_by(sort_by)
    paginator = Paginator(queryset, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    return {
        "page_obj": page_obj,
        "tickets": page_obj.object_list,
        "categories": TicketCategory.objects.filter(is_active=True).order_by("name"),
        "status_choices": Ticket.Status.choices,
        "priority_choices": Ticket.Priority.choices,
        "filters": {
            "q": query,
            "status": status_filter,
            "priority": priority_filter,
            "category": category_filter,
            "sort": sort_by,
        },
    }


@user_required
def create_ticket_view(request):
    """Allow users to submit tickets, pre-populated from AI Smart Recommendations when provided."""
    initial_data = {}
    if request.method == "GET":
        desc_param = request.GET.get("description", "").strip()
        cat_param = request.GET.get("category", "").strip()
        prio_param = request.GET.get("priority", "").strip().upper()
        if desc_param:
            initial_data["description"] = desc_param
            initial_data["title"] = desc_param[:90] + ("..." if len(desc_param) > 90 else "")
        if cat_param:
            matched_cat = TicketCategory.objects.filter(name__iexact=cat_param, is_active=True).first()
            if matched_cat:
                initial_data["category"] = matched_cat.pk
        if prio_param in dict(Ticket.Priority.choices):
            initial_data["priority"] = prio_param

    if request.method == "POST":
        form = TicketCreateForm(request.POST, request.FILES)
        if form.is_valid():
            ai_data = analyze_ticket_content(
                form.cleaned_data["title"],
                form.cleaned_data["description"],
            )
            if ai_data.get("prompt_blocked"):
                log_security_event(
                    event_type=SecurityLog.EventType.AI_PROMPT_BLOCKED,
                    severity=SecurityLog.Severity.WARNING,
                    request=request,
                    actor=request.user,
                    description=f"Suspected prompt injection flagged while creating ticket by '{request.user.username}'.",
                )

            with transaction.atomic():
                ticket = form.save(commit=False)
                ticket.created_by = request.user
                ticket.ai_suggested_priority = ai_data["suggested_priority"]
                ticket.status = Ticket.Status.OPEN
                ticket.save()

                uploaded_file = form.cleaned_data.get("attachment")
                if uploaded_file:
                    safe_name = os.path.basename(uploaded_file.name or "attachment")[:255]
                    TicketAttachment.objects.create(
                        ticket=ticket,
                        uploaded_by=request.user,
                        file=uploaded_file,
                        original_filename=safe_name,
                        file_size=uploaded_file.size,
                        content_type=getattr(uploaded_file, "content_type", "")[:100],
                    )

                AIAnalysis.objects.create(
                    ticket=ticket,
                    suggested_category=ai_data["suggested_category"],
                    suggested_department=ai_data["suggested_department"],
                    suggested_priority=ai_data["suggested_priority"],
                    sentiment=ai_data["sentiment"],
                    summary=ai_data["summary"],
                    recommended_steps=ai_data["recommended_steps"],
                    engine_used=ai_data["engine_used"],
                )

                TicketHistory.objects.create(
                    ticket=ticket,
                    actor=request.user,
                    action="Ticket Created",
                    new_value=ticket.get_status_display(),
                    note=f"Created with {ticket.get_priority_display()} priority in {ticket.category.name}.",
                )

                notify_ticket_created(ticket)

            messages.success(request, f"Ticket {ticket.ticket_number} created successfully!")
            return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)
        else:
            if "attachment" in form.errors:
                log_security_event(
                    event_type=SecurityLog.EventType.INVALID_FILE_UPLOAD,
                    severity=SecurityLog.Severity.WARNING,
                    request=request,
                    actor=request.user,
                    description=f"Rejected invalid attachment on ticket creation: {form.errors['attachment'].as_text()}",
                )
    else:
        form = TicketCreateForm(initial=initial_data)

    return render(request, "user/create_ticket.html", {"form": form})


@user_required
def my_tickets_view(request):
    """List tickets owned by the currently authenticated user."""
    qs = Ticket.objects.filter(created_by=request.user).select_related("category", "assigned_agent")
    ctx = _apply_ticket_filters(request, qs)
    return render(request, "user/my_tickets.html", ctx)


@login_required
def agent_assigned_tickets_view(request):
    """List tickets assigned to the logged-in Support Agent (or all assigned for Admin)."""
    if not (request.user.is_agent_role or request.user.is_admin_role):
        log_security_event(
            event_type=SecurityLog.EventType.PERMISSION_DENIED,
            severity=SecurityLog.Severity.WARNING,
            request=request,
            actor=request.user,
            description=f"User '{request.user.username}' attempted to access agent ticket queue.",
        )
        return HttpResponseForbidden(render(request, "errors/403.html").content)

    qs = Ticket.objects.select_related("category", "created_by", "assigned_agent")
    if request.user.is_agent_role:
        qs = qs.filter(assigned_agent=request.user)
    else:
        qs = qs.filter(assigned_agent__isnull=False)

    ctx = _apply_ticket_filters(request, qs)
    return render(request, "agent/assigned_tickets.html", ctx)


@login_required
def ticket_detail_view(request, ticket_number: str):
    """Role-aware ticket detail page enforcing strict ownership & RBAC."""
    ticket, error_response = _get_authorized_ticket_or_403(request, ticket_number)
    if error_response:
        return error_response

    if request.user.is_user_role:
        comments = ticket.comments.filter(is_internal=False).select_related("author")
        template_name = "user/ticket_detail.html"
    elif request.user.is_agent_role:
        comments = ticket.comments.all().select_related("author")
        template_name = "agent/ticket_detail.html"
    else:
        comments = ticket.comments.all().select_related("author")
        template_name = "admin/ticket_detail.html"

    ai_analysis = getattr(ticket, "ai_analysis", None)
    feedback_obj = getattr(ticket, "feedback", None)
    history = ticket.history.select_related("actor")[:30]
    attachments = ticket.attachments.select_related("uploaded_by")

    comment_form = TicketCommentForm()
    assign_form = TicketAssignForm(initial={"assigned_agent": ticket.assigned_agent_id}) if request.user.is_admin_role else None
    feedback_form = FeedbackForm() if (request.user.is_user_role and not feedback_obj and ticket.status in {Ticket.Status.RESOLVED, Ticket.Status.CLOSED}) else None

    return render(
        request,
        template_name,
        {
            "ticket": ticket,
            "comments": comments,
            "attachments": attachments,
            "history": history,
            "ai_analysis": ai_analysis,
            "feedback_obj": feedback_obj,
            "comment_form": comment_form,
            "assign_form": assign_form,
            "feedback_form": feedback_form,
            "status_choices": Ticket.Status.choices,
            "priority_choices": Ticket.Priority.choices,
        },
    )


@login_required
@require_POST
def add_comment_view(request, ticket_number: str):
    """Add a comment (and optional validated attachment) to an authorized ticket."""
    ticket, error_response = _get_authorized_ticket_or_403(request, ticket_number)
    if error_response:
        return error_response

    form = TicketCommentForm(request.POST, request.FILES)
    if form.is_valid():
        with transaction.atomic():
            comment = form.save(commit=False)
            comment.ticket = ticket
            comment.author = request.user
            # Only Agents and Admins may mark a comment as an internal note
            if request.user.is_user_role:
                comment.is_internal = False
            comment.is_ai_assisted = request.POST.get("is_ai_assisted") == "true"
            comment.save()

            uploaded = form.cleaned_data.get("attachment")
            if uploaded:
                TicketAttachment.objects.create(
                    ticket=ticket,
                    uploaded_by=request.user,
                    file=uploaded,
                    original_filename=os.path.basename(uploaded.name or "attachment")[:255],
                    file_size=uploaded.size,
                    content_type=getattr(uploaded, "content_type", "")[:100],
                )

            TicketHistory.objects.create(
                ticket=ticket,
                actor=request.user,
                action="Internal Note Added" if comment.is_internal else "Comment Added",
                note=comment.body[:180],
            )
            ticket.save(update_fields=["updated_at"])
            notify_ticket_comment(ticket, comment)

        messages.success(request, "Your update has been posted.")
    else:
        if "attachment" in form.errors:
            log_security_event(
                event_type=SecurityLog.EventType.INVALID_FILE_UPLOAD,
                severity=SecurityLog.Severity.WARNING,
                request=request,
                actor=request.user,
                description=f"Rejected invalid attachment on comment for {ticket.ticket_number}: {form.errors['attachment'].as_text()}",
            )
        for field, errs in form.errors.items():
            messages.error(request, f"{field}: {' '.join(errs)}")

    return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)


@admin_required
@require_POST
def assign_ticket_view(request, ticket_number: str):
    """Admin-only view to assign a Support Agent inside an atomic transaction."""
    ticket = get_object_or_404(Ticket, ticket_number=ticket_number)
    form = TicketAssignForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please select a valid active Support Agent.")
        return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)

    agent = form.cleaned_data["assigned_agent"]
    with transaction.atomic():
        old_agent = ticket.assigned_agent.display_name if ticket.assigned_agent else "Unassigned"
        old_status = ticket.status
        ticket.assigned_agent = agent
        if ticket.status == Ticket.Status.OPEN:
            ticket.status = Ticket.Status.ASSIGNED
        ticket.save(update_fields=["assigned_agent", "status", "updated_at"])

        TicketHistory.objects.create(
            ticket=ticket,
            actor=request.user,
            action="Agent Assigned",
            field_name="assigned_agent",
            old_value=old_agent,
            new_value=agent.display_name,
            note=f"Status: {old_status} -> {ticket.status}",
        )
        log_security_event(
            event_type=SecurityLog.EventType.TICKET_ASSIGNED,
            severity=SecurityLog.Severity.INFO,
            request=request,
            actor=request.user,
            description=f"Admin '{request.user.username}' assigned {ticket.ticket_number} to '{agent.username}'.",
            metadata={"ticket_number": ticket.ticket_number, "agent": agent.username},
        )
        notify_ticket_assigned(ticket, request.user)

    messages.success(request, f"Ticket {ticket.ticket_number} assigned to {agent.display_name}.")
    return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)


@login_required
@require_POST
def update_ticket_status_view(request, ticket_number: str):
    """Update ticket status (Admin or assigned Agent) or priority (Admin only)."""
    ticket, error_response = _get_authorized_ticket_or_403(request, ticket_number)
    if error_response:
        return error_response

    if request.user.is_user_role:
        log_security_event(
            event_type=SecurityLog.EventType.PERMISSION_DENIED,
            severity=SecurityLog.Severity.WARNING,
            request=request,
            actor=request.user,
            description=f"User '{request.user.username}' attempted unauthorized status/priority update on {ticket.ticket_number}.",
        )
        return HttpResponseForbidden(render(request, "errors/403.html").content)

    new_status = request.POST.get("status", "").strip()
    new_priority = request.POST.get("priority", "").strip()

    with transaction.atomic():
        changed = False
        if new_status and new_status in dict(Ticket.Status.choices) and new_status != ticket.status:
            old_status = ticket.status
            ticket.status = new_status
            if new_status == Ticket.Status.RESOLVED and not ticket.resolved_at:
                ticket.resolved_at = timezone.now()
            if new_status == Ticket.Status.CLOSED and not ticket.closed_at:
                ticket.closed_at = timezone.now()
            changed = True

            TicketHistory.objects.create(
                ticket=ticket,
                actor=request.user,
                action="Status Updated",
                field_name="status",
                old_value=old_status,
                new_value=new_status,
            )
            log_security_event(
                event_type=SecurityLog.EventType.TICKET_STATUS_CHANGED,
                severity=SecurityLog.Severity.INFO,
                request=request,
                actor=request.user,
                description=f"{ticket.ticket_number} status changed from {old_status} to {new_status}.",
            )
            notify_ticket_status_changed(ticket, old_status, new_status, request.user)

        if new_priority and new_priority in dict(Ticket.Priority.choices) and new_priority != ticket.priority:
            if not request.user.is_admin_role:
                messages.error(request, "Only administrators may change ticket priority.")
                return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)
            old_priority = ticket.priority
            ticket.priority = new_priority
            changed = True
            TicketHistory.objects.create(
                ticket=ticket,
                actor=request.user,
                action="Priority Updated",
                field_name="priority",
                old_value=old_priority,
                new_value=new_priority,
            )
            notify_ticket_priority_changed(ticket, old_priority, new_priority, request.user)

        if changed:
            ticket.save()
            messages.success(request, f"Ticket {ticket.ticket_number} updated.")

    return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)


@user_required
@require_POST
def reopen_ticket_view(request, ticket_number: str):
    """Allow ticket owner to reopen eligible RESOLVED/CLOSED tickets."""
    ticket, error_response = _get_authorized_ticket_or_403(request, ticket_number)
    if error_response:
        return error_response

    if not ticket.can_reopen:
        messages.warning(request, "This ticket is not eligible to be reopened.")
        return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)

    with transaction.atomic():
        old_status = ticket.status
        ticket.status = Ticket.Status.OPEN if not ticket.assigned_agent else Ticket.Status.IN_PROGRESS
        ticket.resolved_at = None
        ticket.closed_at = None
        ticket.reopen_count += 1
        ticket.save()

        TicketHistory.objects.create(
            ticket=ticket,
            actor=request.user,
            action="Ticket Reopened",
            field_name="status",
            old_value=old_status,
            new_value=ticket.status,
            note=f"Reopened by customer (reopen #{ticket.reopen_count}).",
        )
        notify_ticket_status_changed(ticket, old_status, Ticket.Status.OPEN, request.user)

    messages.info(request, f"Ticket {ticket.ticket_number} has been reopened.")
    return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)


@user_required
@require_POST
def submit_feedback_view(request, ticket_number: str):
    """Allow ticket owner to rate and review resolved/closed tickets."""
    ticket, error_response = _get_authorized_ticket_or_403(request, ticket_number)
    if error_response:
        return error_response

    if ticket.status not in {Ticket.Status.RESOLVED, Ticket.Status.CLOSED}:
        messages.warning(request, "Feedback can only be submitted once a ticket is Resolved or Closed.")
        return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)

    if hasattr(ticket, "feedback"):
        messages.info(request, "Feedback has already been recorded for this ticket.")
        return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)

    form = FeedbackForm(request.POST)
    if form.is_valid():
        fb = form.save(commit=False)
        fb.ticket = ticket
        fb.submitted_by = request.user
        fb.save()
        TicketHistory.objects.create(
            ticket=ticket,
            actor=request.user,
            action="Feedback Submitted",
            new_value=f"{fb.rating}/5",
            note=fb.comment[:180],
        )
        messages.success(request, "Thank you for submitting your support feedback!")
    else:
        messages.error(request, "Please select a valid rating between 1 and 5.")

    return redirect("tickets:ticket_detail", ticket_number=ticket.ticket_number)


# ---------------------------------------------------------------------------
# DRF & AJAX AI Endpoints (Rate-Limited + RBAC Protected)
# ---------------------------------------------------------------------------

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@api_rate_limit("smart_recommend", limit=25, window_seconds=60)
def smart_recommend_api(request):
    """Pre-ticket AI Smart Recommendation API."""
    serializer = SmartRecommendationRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({"error": "Please describe your problem (at least 3 characters)."}, status=drf_status.HTTP_400_BAD_REQUEST)

    problem_text = serializer.validated_data["problem_text"]
    result = get_smart_recommendations(problem_text)
    if result.get("prompt_blocked"):
        log_security_event(
            event_type=SecurityLog.EventType.AI_PROMPT_BLOCKED,
            severity=SecurityLog.Severity.WARNING,
            request=request,
            actor=request.user,
            description=f"Blocked suspected prompt injection in AI recommendations from '{request.user.username}'.",
        )
    return Response(result)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@api_rate_limit("ai_agent_assist", limit=20, window_seconds=60)
def ai_suggest_reply_api(request, ticket_number: str):
    """Generate an AI troubleshooting reply draft for Agents/Admins (requires manual send approval)."""
    if request.user.is_user_role:
        return Response({"error": "Only support agents and administrators can generate agent response drafts."}, status=drf_status.HTTP_403_FORBIDDEN)

    ticket = get_object_or_404(Ticket.objects.select_related("category", "created_by"), ticket_number=ticket_number)
    if not _user_can_access_ticket(request.user, ticket):
        return Response({"error": "You are not authorized to access this ticket."}, status=drf_status.HTTP_403_FORBIDDEN)

    notes = str(request.data.get("notes", ""))[:500]
    result = suggest_agent_reply(ticket, agent_notes=notes)
    AIAnalysis.objects.update_or_create(
        ticket=ticket,
        defaults={
            "suggested_agent_response": result["draft_reply"],
            "engine_used": result["engine_used"],
        },
    )
    return Response(result)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@api_rate_limit("ai_summarize", limit=20, window_seconds=60)
def ai_summarize_ticket_api(request, ticket_number: str):
    """Summarize a ticket conversation for Agents/Admins."""
    if request.user.is_user_role:
        return Response({"error": "Forbidden"}, status=drf_status.HTTP_403_FORBIDDEN)

    ticket = get_object_or_404(Ticket.objects.select_related("category", "created_by"), ticket_number=ticket_number)
    if not _user_can_access_ticket(request.user, ticket):
        return Response({"error": "Forbidden"}, status=drf_status.HTTP_403_FORBIDDEN)

    result = summarize_ticket_thread(ticket)
    AIAnalysis.objects.update_or_create(
        ticket=ticket,
        defaults={"summary": result["summary"], "engine_used": result["engine_used"]},
    )
    return Response(result)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@api_rate_limit("ticket_list_api", limit=60, window_seconds=60)
def ticket_list_api(request):
    """Role-scoped ticket summary API endpoint."""
    qs = Ticket.objects.select_related("category", "created_by", "assigned_agent")
    if request.user.is_user_role:
        qs = qs.filter(created_by=request.user)
    elif request.user.is_agent_role:
        qs = qs.filter(assigned_agent=request.user)

    serializer = TicketSummarySerializer(qs[:50], many=True)
    return Response({"tickets": serializer.data})

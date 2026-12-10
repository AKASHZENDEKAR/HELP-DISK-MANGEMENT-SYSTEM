"""Notification dispatch helpers for ticket lifecycle events."""

from django.urls import reverse

from accounts.models import User
from notifications.models import Notification


def _ticket_url(ticket) -> str:
    return reverse("tickets:ticket_detail", kwargs={"ticket_number": ticket.ticket_number})


def notify_user(recipient, *, title: str, message: str, ticket=None, actor=None) -> Notification | None:
    if recipient is None:
        return None
    if actor is not None and recipient.pk == actor.pk:
        return None
    link = _ticket_url(ticket) if ticket is not None else ""
    return Notification.objects.create(
        recipient=recipient,
        actor=actor,
        ticket=ticket,
        title=title[:150],
        message=message,
        link=link,
    )


def notify_ticket_created(ticket) -> None:
    """Confirm ticket creation to the user and alert active administrators."""
    Notification.objects.create(
        recipient=ticket.created_by,
        actor=ticket.created_by,
        ticket=ticket,
        title=f"Ticket {ticket.ticket_number} Created",
        message=f"Your support ticket '{ticket.title}' has been submitted with {ticket.get_priority_display()} priority.",
        link=_ticket_url(ticket),
    )
    admins = User.objects.filter(role=User.Role.ADMIN, is_active=True)
    for admin_user in admins:
        notify_user(
            admin_user,
            actor=ticket.created_by,
            ticket=ticket,
            title=f"New {ticket.get_priority_display()} Ticket: {ticket.ticket_number}",
            message=f"{ticket.created_by.display_name} submitted '{ticket.title}' ({ticket.category.name}).",
        )


def notify_ticket_assigned(ticket, actor) -> None:
    """Notify both the ticket owner and the newly assigned Support Agent."""
    if ticket.assigned_agent:
        notify_user(
            ticket.assigned_agent,
            actor=actor,
            ticket=ticket,
            title=f"Ticket Assigned: {ticket.ticket_number}",
            message=f"You have been assigned to '{ticket.title}' ({ticket.get_priority_display()} priority).",
        )
        notify_user(
            ticket.created_by,
            actor=actor,
            ticket=ticket,
            title=f"Agent Assigned to {ticket.ticket_number}",
            message=f"{ticket.assigned_agent.display_name} is now handling your ticket '{ticket.title}'.",
        )


def notify_ticket_comment(ticket, comment) -> None:
    """Notify the user when an agent/admin replies publicly, or the agent when the user replies."""
    if comment.is_internal:
        return

    author = comment.author
    if author.pk == ticket.created_by_id:
        if ticket.assigned_agent:
            notify_user(
                ticket.assigned_agent,
                actor=author,
                ticket=ticket,
                title=f"New User Reply on {ticket.ticket_number}",
                message=f"{author.display_name} added a comment: {comment.body[:120]}",
            )
    else:
        notify_user(
            ticket.created_by,
            actor=author,
            ticket=ticket,
            title=f"Support Reply on {ticket.ticket_number}",
            message=f"{author.display_name} replied: {comment.body[:120]}",
        )


def notify_ticket_status_changed(ticket, old_status: str, new_status: str, actor) -> None:
    """Notify ticket creator (and agent if reopened) when status changes."""
    status_label = ticket.get_status_display()
    if new_status == ticket.Status.RESOLVED:
        title = f"Ticket {ticket.ticket_number} Resolved"
        msg = f"Your ticket '{ticket.title}' has been marked Resolved. You can submit feedback or reopen if needed."
    elif old_status in {ticket.Status.RESOLVED, ticket.Status.CLOSED} and new_status in {
        ticket.Status.OPEN,
        ticket.Status.IN_PROGRESS,
    }:
        title = f"Ticket {ticket.ticket_number} Reopened"
        msg = f"Ticket '{ticket.title}' was reopened ({status_label}) by {actor.display_name}."
        if ticket.assigned_agent:
            notify_user(
                ticket.assigned_agent,
                actor=actor,
                ticket=ticket,
                title=title,
                message=msg,
            )
    else:
        title = f"Ticket {ticket.ticket_number} Status: {status_label}"
        msg = f"Ticket '{ticket.title}' moved from {old_status.replace('_', ' ').title()} to {status_label}."

    notify_user(
        ticket.created_by,
        actor=actor,
        ticket=ticket,
        title=title,
        message=msg,
    )


def notify_ticket_priority_changed(ticket, old_priority: str, new_priority: str, actor) -> None:
    """Notify assigned agent when priority changes."""
    if ticket.assigned_agent:
        notify_user(
            ticket.assigned_agent,
            actor=actor,
            ticket=ticket,
            title=f"Priority Updated on {ticket.ticket_number}",
            message=f"Priority changed from {old_priority} to {new_priority} on '{ticket.title}'.",
        )

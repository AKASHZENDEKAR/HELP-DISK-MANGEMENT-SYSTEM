"""Notification management views and JSON unread endpoints."""

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from notifications.models import Notification


@login_required
def notification_list_view(request):
    notifications = Notification.objects.filter(recipient=request.user).select_related("ticket")[:100]
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    return render(
        request,
        "notifications/list.html",
        {
            "notifications": notifications,
            "unread_count": unread_count,
        },
    )


@login_required
@require_POST
def mark_read_view(request, pk: int):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=["is_read"])
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True})
    if notification.link:
        return redirect(notification.link)
    return redirect("notifications:list")


@login_required
@require_POST
def mark_all_read_view(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True})
    return redirect("notifications:list")


@login_required
def unread_feed_api(request):
    qs = Notification.objects.filter(recipient=request.user, is_read=False).order_by("-created_at")
    items = [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "link": n.link,
            "created_at": n.created_at.strftime("%b %d, %H:%M"),
        }
        for n in qs[:10]
    ]
    return JsonResponse({"unread_count": qs.count(), "items": items})

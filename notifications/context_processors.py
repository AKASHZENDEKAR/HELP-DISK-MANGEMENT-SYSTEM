"""Template context processor exposing unread notification counts and dropdown items."""

from notifications.models import Notification


def notification_context(request):
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return {"unread_notification_count": 0, "recent_notifications": []}

    unread_count = Notification.objects.filter(recipient=user, is_read=False).count()
    recent = Notification.objects.filter(recipient=user).select_related("ticket")[:6]
    return {
        "unread_notification_count": unread_count,
        "recent_notifications": recent,
    }

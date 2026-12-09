from django.urls import path

from notifications import views

app_name = "notifications"

urlpatterns = [
    path("", views.notification_list_view, name="list"),
    path("<int:pk>/read/", views.mark_read_view, name="mark_read"),
    path("mark-all-read/", views.mark_all_read_view, name="mark_all_read"),
    path("api/unread/", views.unread_feed_api, name="unread_api"),
]

from django.urls import path

from security import views

app_name = "security"

urlpatterns = [
    path("logs/", views.security_logs_view, name="security_logs"),
]

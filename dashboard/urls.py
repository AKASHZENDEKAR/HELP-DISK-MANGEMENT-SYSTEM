from django.urls import path

from dashboard import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("health/", views.health_check_view, name="health"),
    path("dashboard/", views.dashboard_redirect_view, name="redirect"),
    # Admin Console
    path("admin-panel/", views.admin_dashboard_view, name="admin_dashboard"),
    path("admin-panel/users/", views.admin_users_view, name="admin_users"),
    path("admin-panel/agents/", views.admin_agents_view, name="admin_agents"),
    path("admin-panel/tickets/", views.admin_tickets_view, name="admin_tickets"),
    path("admin-panel/categories/", views.admin_categories_view, name="admin_categories"),
    path("admin-panel/ai-insights/", views.admin_ai_insights_view, name="admin_ai_insights"),
    path("admin-panel/settings/", views.admin_settings_view, name="admin_settings"),
    # User Console
    path("user-panel/", views.user_dashboard_view, name="user_dashboard"),
    # Agent Console
    path("agent-panel/", views.agent_dashboard_view, name="agent_dashboard"),
    path("agent-panel/toggle-availability/", views.toggle_agent_availability_view, name="agent_toggle_availability"),
]

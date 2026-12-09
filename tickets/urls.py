from django.urls import path

from tickets import views

app_name = "tickets"

urlpatterns = [
    path("create/", views.create_ticket_view, name="create_ticket"),
    path("my/", views.my_tickets_view, name="my_tickets"),
    path("assigned/", views.agent_assigned_tickets_view, name="assigned_tickets"),
    # DRF / JSON APIs
    path("api/list/", views.ticket_list_api, name="api_list"),
    path("api/smart-recommend/", views.smart_recommend_api, name="api_smart_recommend"),
    path("api/<str:ticket_number>/ai-suggest-reply/", views.ai_suggest_reply_api, name="api_ai_suggest_reply"),
    path("api/<str:ticket_number>/ai-summarize/", views.ai_summarize_ticket_api, name="api_ai_summarize"),
    # Ticket detail & mutations (placed after specific routes)
    path("<str:ticket_number>/", views.ticket_detail_view, name="ticket_detail"),
    path("<str:ticket_number>/comment/", views.add_comment_view, name="add_comment"),
    path("<str:ticket_number>/assign/", views.assign_ticket_view, name="assign_ticket"),
    path("<str:ticket_number>/status/", views.update_ticket_status_view, name="update_status"),
    path("<str:ticket_number>/reopen/", views.reopen_ticket_view, name="reopen_ticket"),
    path("<str:ticket_number>/feedback/", views.submit_feedback_view, name="submit_feedback"),
]

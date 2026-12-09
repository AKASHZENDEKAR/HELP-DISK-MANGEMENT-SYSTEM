from django.urls import path

from chatbot import views

app_name = "chatbot"

urlpatterns = [
    path("", views.chatbot_page_view, name="chat"),
    path("api/ask/", views.chatbot_ask_api, name="api_ask"),
    path("api/history/", views.chatbot_history_api, name="api_history"),
    path("api/clear/", views.chatbot_clear_api, name="api_clear"),
]

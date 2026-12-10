"""HelpDesk AI Assistant views and rate-limited user-scoped API endpoints."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from chatbot.ai_chatbot import SUGGESTED_QUESTIONS, generate_chatbot_reply
from chatbot.models import ChatMessage
from security.models import SecurityLog
from security.ratelimit import api_rate_limit
from security.services import log_security_event


@login_required
def chatbot_page_view(request):
    """Dedicated full-screen AI Assistant view with user-scoped chat history."""
    history = ChatMessage.objects.filter(user=request.user).order_by("created_at")[:50]
    initial_messages = [
        {
            "id": m.id,
            "sender": m.sender,
            "content": m.content,
            "suggested_category": m.suggested_category,
            "engine_used": m.engine_used,
        }
        for m in history
    ]
    return render(
        request,
        "chatbot/chatbot.html",
        {
            "chat_history": history,
            "initial_messages": initial_messages,
            "suggested_questions": SUGGESTED_QUESTIONS,
        },
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@api_rate_limit("chatbot_ask", limit=25, window_seconds=60)
def chatbot_ask_api(request):
    """Rate-limited chatbot endpoint storing conversation history scoped to request.user."""
    message_text = str(request.data.get("message", "")).strip()
    if not message_text:
        return Response({"error": "Please enter a message."}, status=status.HTTP_400_BAD_REQUEST)
    if len(message_text) > 1500:
        return Response(
            {"error": "Message cannot exceed 1,500 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    result = generate_chatbot_reply(message_text, request.user)
    if result.get("prompt_blocked"):
        log_security_event(
            event_type=SecurityLog.EventType.AI_PROMPT_BLOCKED,
            severity=SecurityLog.Severity.WARNING,
            request=request,
            actor=request.user,
            description=f"Blocked suspected prompt injection in AI chatbot from '{request.user.username}'.",
        )

    ChatMessage.objects.create(
        user=request.user,
        sender=ChatMessage.SenderRole.USER,
        content=message_text,
        suggested_category=result["suggested_category"],
        engine_used=result["engine_used"],
    )
    bot_msg = ChatMessage.objects.create(
        user=request.user,
        sender=ChatMessage.SenderRole.ASSISTANT,
        content=result["reply"],
        suggested_category=result["suggested_category"],
        engine_used=result["engine_used"],
    )

    return Response(
        {
            "id": bot_msg.id,
            "reply": result["reply"],
            "suggested_category": result["suggested_category"],
            "engine_used": result["engine_used"],
            "created_at": bot_msg.created_at.strftime("%H:%M"),
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def chatbot_history_api(request):
    """Return ONLY the authenticated user's own chat history."""
    messages_qs = ChatMessage.objects.filter(user=request.user).order_by("created_at")[:50]
    data = [
        {
            "id": m.id,
            "sender": m.sender,
            "content": m.content,
            "suggested_category": m.suggested_category,
            "engine_used": m.engine_used,
            "created_at": m.created_at.strftime("%H:%M"),
        }
        for m in messages_qs
    ]
    return Response({"messages": data, "suggested_questions": SUGGESTED_QUESTIONS})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def chatbot_clear_api(request):
    """Clear ONLY the authenticated user's own chat history."""
    deleted_count, _ = ChatMessage.objects.filter(user=request.user).delete()
    return Response({"ok": True, "deleted": deleted_count})

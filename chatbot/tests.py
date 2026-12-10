from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from chatbot.models import ChatMessage


class ChatbotAndRateLimitTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user_a = User.objects.create_user(
            username="chat_a", email="chata@example.com", password="StrongPassword!123", role=User.Role.USER
        )
        self.user_b = User.objects.create_user(
            username="chat_b", email="chatb@example.com", password="StrongPassword!123", role=User.Role.USER
        )

    def test_chatbot_answers_and_user_isolation(self):
        self.client.force_login(self.user_a)
        page_resp = self.client.get(reverse("chatbot:chat"))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'id="react-chatbot-page-root"')
        self.assertContains(page_resp, "react_widgets.js")

        resp = self.client.post(
            reverse("chatbot:api_ask"),
            {"message": "My internet is not working."},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["suggested_category"], "Network Issue")
        self.assertIn("Wi-Fi", resp.json()["reply"])

        # User B must not see User A's chat history
        self.client.force_login(self.user_b)
        hist = self.client.get(reverse("chatbot:api_history"))
        self.assertEqual(hist.status_code, 200)
        self.assertEqual(hist.json()["messages"], [])

        # Clear by User B does not delete User A's messages
        self.client.post(reverse("chatbot:api_clear"), {}, content_type="application/json")
        self.assertEqual(ChatMessage.objects.filter(user=self.user_a).count(), 2)

    def test_chatbot_openai_fallback_and_rate_limit(self):
        self.client.force_login(self.user_a)
        ask_url = reverse("chatbot:api_ask")

        with patch("chatbot.ai_chatbot.settings.OPENAI_API_KEY", ""):
            for idx in range(25):
                r = self.client.post(ask_url, {"message": f"How do I track my ticket? ({idx})"}, content_type="application/json")
                self.assertEqual(r.status_code, 200)

            # 26th request within 60s must trigger HTTP 429 rate limit
            limited = self.client.post(ask_url, {"message": "Rate limit check"}, content_type="application/json")
            self.assertEqual(limited.status_code, 429)
            self.assertIn("Retry-After", limited.headers)

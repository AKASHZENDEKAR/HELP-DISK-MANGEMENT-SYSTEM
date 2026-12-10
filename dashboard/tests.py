from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import SupportAgentProfile, User
from security.models import SecurityLog


class DashboardAndRBACTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser(
            username="admin_dash",
            email="admindash@example.com",
            password="StrongPassword!123",
            role=User.Role.ADMIN,
        )
        self.user = User.objects.create_user(
            username="user_dash",
            email="userdash@example.com",
            password="StrongPassword!123",
            role=User.Role.USER,
        )
        self.agent = User.objects.create_user(
            username="agent_dash",
            email="agentdash@example.com",
            password="StrongPassword!123",
            role=User.Role.AGENT,
        )
        SupportAgentProfile.objects.create(user=self.agent, specialty="Hardware")

    def test_landing_page_and_health_check(self):
        home = self.client.get(reverse("dashboard:home"))
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, "Smart Support.")
        self.assertContains(home, "HELPDESK")

        health = self.client.get(reverse("dashboard:health"))
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

    def test_user_cannot_access_admin_or_agent_pages(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("dashboard:user_dashboard")).status_code, 200)
        for route in [
            "dashboard:admin_dashboard",
            "dashboard:admin_users",
            "dashboard:admin_agents",
            "dashboard:admin_tickets",
            "dashboard:admin_categories",
            "dashboard:admin_ai_insights",
            "dashboard:admin_settings",
            "reports:dashboard",
            "security:security_logs",
            "dashboard:agent_dashboard",
        ]:
            resp = self.client.get(reverse(route))
            self.assertEqual(resp.status_code, 403, f"Expected 403 for {route}")
        self.assertTrue(SecurityLog.objects.filter(event_type=SecurityLog.EventType.PERMISSION_DENIED).exists())

    def test_agent_cannot_access_admin_or_user_pages(self):
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(reverse("dashboard:agent_dashboard")).status_code, 200)
        for route in ["dashboard:admin_dashboard", "reports:dashboard", "security:security_logs", "dashboard:user_dashboard"]:
            self.assertEqual(self.client.get(reverse(route)).status_code, 403)

    def test_admin_can_access_all_admin_consoles_and_create_agent(self):
        self.client.force_login(self.admin)
        for route in [
            "dashboard:admin_dashboard",
            "dashboard:admin_users",
            "dashboard:admin_agents",
            "dashboard:admin_tickets",
            "dashboard:admin_categories",
            "dashboard:admin_ai_insights",
            "dashboard:admin_settings",
            "reports:dashboard",
            "reports:export_csv",
            "security:security_logs",
        ]:
            self.assertEqual(self.client.get(reverse(route)).status_code, 200, f"Failed for {route}")

        # Admin provisions a Support Agent
        resp = self.client.post(
            reverse("dashboard:admin_agents"),
            {
                "username": "agent_new",
                "first_name": "Alex",
                "last_name": "Agent",
                "email": "agentnew@example.com",
                "department": "IT Support",
                "specialty": "Databases",
                "max_active_tickets": 10,
                "password1": "StrongPassword!123",
                "password2": "StrongPassword!123",
            },
        )
        self.assertRedirects(resp, reverse("dashboard:admin_agents"))
        created_agent = User.objects.get(username="agent_new")
        self.assertEqual(created_agent.role, User.Role.AGENT)
        self.assertTrue(hasattr(created_agent, "agent_profile"))

        # Reports view works cleanly with resolved tickets & date filters
        from django.utils import timezone
        from tickets.models import Ticket, TicketCategory

        cat = TicketCategory.objects.first()
        t = Ticket.objects.create(
            title="Resolved report test",
            description="Testing reports duration calculation",
            category=cat,
            created_by=self.user,
            assigned_agent=created_agent,
            status=Ticket.Status.RESOLVED,
            resolved_at=timezone.now(),
        )
        rep = self.client.get(reverse("reports:dashboard"), {"start_date": "2020-01-01"})
        self.assertEqual(rep.status_code, 200)
        self.assertContains(rep, "Resolved Tickets")
        self.assertTrue(t.ticket_number.startswith("HD-"))

        # User dashboard includes React Smart Recommendations & floating chatbot roots
        self.client.force_login(self.user)
        user_dash = self.client.get(reverse("dashboard:user_dashboard"))
        self.assertEqual(user_dash.status_code, 200)
        self.assertContains(user_dash, 'id="react-smart-recommend-root"')
        self.assertContains(user_dash, 'id="react-chatbot-widget-root"')
        self.assertContains(user_dash, "react_widgets.js")

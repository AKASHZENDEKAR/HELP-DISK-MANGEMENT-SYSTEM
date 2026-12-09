from unittest.mock import patch

from django.core.management import call_command
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import SupportAgentProfile, User
from security.models import SecurityLog


class AuthenticationAndPortalTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser(
            username="admin1",
            email="admin1@example.com",
            password="StrongPassword!123",
            role=User.Role.ADMIN,
        )
        self.user = User.objects.create_user(
            username="user1",
            email="user1@example.com",
            password="StrongPassword!123",
            role=User.Role.USER,
        )
        self.agent = User.objects.create_user(
            username="agent1",
            email="agent1@example.com",
            password="StrongPassword!123",
            role=User.Role.AGENT,
        )
        SupportAgentProfile.objects.create(user=self.agent, specialty="Network")

    def test_user_registration_always_creates_user_role(self):
        resp = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newcust",
                "first_name": "New",
                "last_name": "Customer",
                "email": "newcust@example.com",
                "department": "Sales",
                "role": "ADMIN",  # Tampered role must be ignored
                "password1": "StrongPassword!123",
                "password2": "StrongPassword!123",
            },
        )
        self.assertRedirects(resp, reverse("accounts:user_login"))
        created = User.objects.get(username="newcust")
        self.assertEqual(created.role, User.Role.USER)
        self.assertFalse(created.is_staff)
        self.assertFalse(created.is_superuser)
        self.assertTrue(SecurityLog.objects.filter(event_type=SecurityLog.EventType.USER_REGISTERED).exists())

    def test_three_separate_logins_and_role_isolation(self):
        # Admin login succeeds for admin, rejects user
        resp = self.client.post(
            reverse("accounts:admin_login"),
            {"identifier": "user1", "password": "StrongPassword!123"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Access denied for this portal")
        self.assertTrue(SecurityLog.objects.filter(event_type=SecurityLog.EventType.LOGIN_ROLE_MISMATCH).exists())

        resp = self.client.post(
            reverse("accounts:admin_login"),
            {"identifier": "admin1@example.com", "password": "StrongPassword!123"},
        )
        self.assertRedirects(resp, reverse("dashboard:admin_dashboard"))
        self.client.post(reverse("accounts:logout"))

        # User login works with email
        resp = self.client.post(
            reverse("accounts:user_login"),
            {"identifier": "user1@example.com", "password": "StrongPassword!123"},
        )
        self.assertRedirects(resp, reverse("dashboard:user_dashboard"))
        self.client.post(reverse("accounts:logout"))

        # Agent login succeeds for agent, rejects user
        resp = self.client.post(
            reverse("accounts:agent_login"),
            {"identifier": "agent1", "password": "StrongPassword!123"},
        )
        self.assertRedirects(resp, reverse("dashboard:agent_dashboard"))

    def test_invalid_login_and_axes_lockout(self):
        url = reverse("accounts:user_login")
        for _ in range(5):
            resp = self.client.post(url, {"identifier": "user1", "password": "WrongPassword999"})
        self.assertEqual(resp.status_code, 429)
        self.assertTrue(SecurityLog.objects.filter(event_type=SecurityLog.EventType.LOGIN_FAILED).exists())
        self.assertTrue(SecurityLog.objects.filter(event_type=SecurityLog.EventType.LOGIN_LOCKED).exists())

    def test_password_reset_page_loads(self):
        resp = self.client.get(reverse("accounts:password_reset"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Forgot Your Password?")

    def test_create_admin_command_with_seed_categories(self):
        call_command(
            "create_admin",
            "--username",
            "cli_admin",
            "--email",
            "cli_admin@example.com",
            "--password",
            "StrongAdminPass!123",
            "--seed-categories",
        )
        admin_user = User.objects.get(username="cli_admin")
        self.assertEqual(admin_user.role, User.Role.ADMIN)
        self.assertTrue(admin_user.is_superuser)

    def test_duplicate_email_or_integrity_error_handled_cleanly_on_register(self):
        # Direct duplicate email validation
        resp = self.client.post(
            reverse("accounts:register"),
            {
                "username": "unique_user_99",
                "first_name": "Dup",
                "last_name": "User",
                "email": "user1@example.com",
                "department": "IT",
                "password1": "StrongPassword!123",
                "password2": "StrongPassword!123",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "already exists")

        # Concurrent race condition simulated via IntegrityError on save
        with patch("accounts.forms.UserRegistrationForm.save", side_effect=IntegrityError("duplicate email")):
            resp2 = self.client.post(
                reverse("accounts:register"),
                {
                    "username": "race_user",
                    "first_name": "Race",
                    "last_name": "User",
                    "email": "race@example.com",
                    "department": "IT",
                    "password1": "StrongPassword!123",
                    "password2": "StrongPassword!123",
                },
            )
            self.assertEqual(resp2.status_code, 200)
            self.assertContains(resp2, "already exists")

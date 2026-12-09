"""Management command to bootstrap an Admin user and default ticket categories safely."""

import os
from getpass import getpass

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User

DEFAULT_CATEGORIES = [
    ("Hardware Issue", "hardware-issue", "Laptops, monitors, keyboards, docking stations, and physical devices.", "IT Hardware"),
    ("Software Issue", "software-issue", "Desktop apps, OS updates, licenses, and software installations.", "Endpoint Engineering"),
    ("Network Issue", "network-issue", "Wi-Fi connectivity, VPN, DNS, firewall, and office network access.", "Infrastructure & Networking"),
    ("Login and Authentication", "login-authentication", "SSO, password resets, MFA lockouts, and access permissions.", "Identity & Access"),
    ("Email Issue", "email-issue", "Outlook, webmail, delivery errors, calendar sync, and mailbox quota.", "Messaging & Collaboration"),
    ("Printer Issue", "printer-issue", "Office printers, spooler errors, drivers, and network scanning.", "Workplace IT"),
    ("Database Issue", "database-issue", "PostgreSQL, query timeouts, connection pools, and database access.", "Database Administration"),
    ("Application Error", "application-error", "Internal web apps, 500 errors, API failures, and crashes.", "Application Support"),
    ("Other", "other", "General IT inquiries and cross-team service requests.", "General IT Support"),
]


class Command(BaseCommand):
    help = "Securely create an Administrator account and optionally seed default ticket categories."

    def add_arguments(self, parser):
        parser.add_argument("--username", type=str, default=os.environ.get("HELPDESK_ADMIN_USERNAME", ""))
        parser.add_argument("--email", type=str, default=os.environ.get("HELPDESK_ADMIN_EMAIL", ""))
        parser.add_argument("--password", type=str, default=os.environ.get("HELPDESK_ADMIN_PASSWORD", ""))
        parser.add_argument(
            "--seed-categories",
            action="store_true",
            help="Create default HelpDesk AI ticket categories if they do not exist.",
        )
        parser.add_argument(
            "--categories-only",
            action="store_true",
            help="Only seed default ticket categories without creating an admin user.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["seed_categories"] or options["categories_only"]:
            from tickets.models import TicketCategory

            created_count = 0
            for name, slug, desc, dept in DEFAULT_CATEGORIES:
                _, created = TicketCategory.objects.get_or_create(
                    slug=slug,
                    defaults={
                        "name": name,
                        "description": desc,
                        "default_department": dept,
                        "is_active": True,
                    },
                )
                if created:
                    created_count += 1
            self.stdout.write(self.style.SUCCESS(f"Seeded {created_count} new ticket categories."))

        if options["categories_only"]:
            return

        username = options["username"].strip()
        email = options["email"].strip().lower()
        password = options["password"]

        if not username:
            username = input("Admin username: ").strip()
        if not email:
            email = input("Admin email: ").strip().lower()
        if not password:
            password = getpass("Admin password (min 8 chars): ")

        if not username or not email or len(password) < 8:
            raise CommandError("Username, valid email, and password (>= 8 characters) are required.")

        user = User.objects.filter(username=username).first() or User.objects.filter(email=email).first()
        if user:
            user.role = User.Role.ADMIN
            user.is_staff = True
            user.is_superuser = True
            user.is_active = True
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Updated existing admin account '{user.username}'."))
        else:
            user = User.objects.create_superuser(
                username=username,
                email=email,
                password=password,
                role=User.Role.ADMIN,
                department="IT Administration",
            )
            self.stdout.write(self.style.SUCCESS(f"Created new admin account '{user.username}'."))

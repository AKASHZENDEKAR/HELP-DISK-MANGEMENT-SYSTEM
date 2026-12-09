from django.db import migrations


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


def seed_categories(apps, schema_editor):
    TicketCategory = apps.get_model("tickets", "TicketCategory")
    for name, slug, desc, dept in DEFAULT_CATEGORIES:
        TicketCategory.objects.get_or_create(
            slug=slug,
            defaults={
                "name": name,
                "description": desc,
                "default_department": dept,
                "is_active": True,
            },
        )


def unseed_categories(apps, schema_editor):
    TicketCategory = apps.get_model("tickets", "TicketCategory")
    slugs = [c[1] for c in DEFAULT_CATEGORIES]
    TicketCategory.objects.filter(slug__in=slugs).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("tickets", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_categories, reverse_code=unseed_categories),
    ]

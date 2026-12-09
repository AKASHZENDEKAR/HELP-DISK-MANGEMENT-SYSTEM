"""Forms for ticket creation, management, attachments, comments, categories, and feedback."""

from django import forms
from django.core.exceptions import ValidationError

from accounts.models import User
from tickets.models import Feedback, Ticket, TicketCategory, TicketComment
from tickets.validators import validate_uploaded_file


class TicketCreateForm(forms.ModelForm):
    """Ticket creation form with strict file validation on optional attachments."""

    attachment = forms.FileField(
        required=False,
        help_text="Allowed: PNG, JPG, GIF, WEBP, PDF, TXT, LOG, CSV (max 5 MB).",
        widget=forms.ClearableFileInput(attrs={"class": "form-control"}),
    )

    class Meta:
        model = Ticket
        fields = ("title", "category", "priority", "description")
        widgets = {
            "title": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Brief summary of your technical issue"}
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "priority": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 5,
                    "placeholder": "Describe what happened, steps to reproduce, and any error messages...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = TicketCategory.objects.filter(is_active=True).order_by("name")

    def clean_title(self):
        title = (self.cleaned_data.get("title") or "").strip()
        if len(title) < 5:
            raise ValidationError("Please provide a descriptive title (at least 5 characters).")
        return title

    def clean_description(self):
        desc = (self.cleaned_data.get("description") or "").strip()
        if len(desc) < 10:
            raise ValidationError("Please describe the issue in at least 10 characters.")
        return desc

    def clean_attachment(self):
        uploaded = self.cleaned_data.get("attachment")
        if uploaded:
            validate_uploaded_file(uploaded)
        return uploaded


class TicketCommentForm(forms.ModelForm):
    """Comment form supporting optional internal notes for agents/admins."""

    attachment = forms.FileField(
        required=False,
        widget=forms.ClearableFileInput(attrs={"class": "form-control form-control-sm"}),
    )

    class Meta:
        model = TicketComment
        fields = ("body", "is_internal")
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Write your reply or troubleshooting update...",
                }
            ),
            "is_internal": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_body(self):
        body = (self.cleaned_data.get("body") or "").strip()
        if not body:
            raise ValidationError("Comment text cannot be empty.")
        return body

    def clean_attachment(self):
        uploaded = self.cleaned_data.get("attachment")
        if uploaded:
            validate_uploaded_file(uploaded)
        return uploaded


class TicketAssignForm(forms.Form):
    """Admin-only form to assign a Support Agent to a ticket."""

    assigned_agent = forms.ModelChoiceField(
        queryset=User.objects.none(),
        required=True,
        label="Assign Support Agent",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_agent"].queryset = (
            User.objects.filter(role=User.Role.AGENT, is_active=True)
            .select_related("agent_profile")
            .order_by("username")
        )


class TicketCategoryForm(forms.ModelForm):
    """Admin form to add or update support ticket categories."""

    class Meta:
        model = TicketCategory
        fields = ("name", "default_department", "description", "is_active")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., VPN & Remote Access"}),
            "default_department": forms.TextInput(attrs={"class": "form-control", "placeholder": "IT Support"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class FeedbackForm(forms.ModelForm):
    """Customer satisfaction feedback form for resolved/closed tickets."""

    class Meta:
        model = Feedback
        fields = ("rating", "comment")
        widgets = {
            "rating": forms.Select(
                choices=[(5, "5 - Excellent"), (4, "4 - Good"), (3, "3 - Average"), (2, "2 - Poor"), (1, "1 - Very Poor")],
                attrs={"class": "form-select"},
            ),
            "comment": forms.Textarea(
                attrs={"class": "form-control", "rows": 3, "placeholder": "Share feedback on your support experience..."}
            ),
        }

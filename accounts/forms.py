"""Forms for authentication, registration, agent creation, and profile updates."""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import SupportAgentProfile, User
from security.models import SecurityLog
from security.services import log_security_event


class RoleLoginForm(forms.Form):
    """
    Login form verifying credentials AND matching user role on the server.

    Supports either username or email address as the login identifier.
    """

    identifier = forms.CharField(
        label="Email or Username",
        max_length=254,
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "placeholder": "Enter your email or username",
                "autocomplete": "username",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control form-control-lg",
                "placeholder": "Enter your password",
                "autocomplete": "current-password",
            }
        ),
    )

    def __init__(self, request=None, expected_role: str = User.Role.USER, *args, **kwargs):
        self.request = request
        self.expected_role = expected_role
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = (cleaned_data.get("identifier") or "").strip()
        password = cleaned_data.get("password") or ""

        if not identifier or not password:
            return cleaned_data

        # Resolve email -> username so django-axes tracks lockouts consistently
        lookup_username = identifier
        if "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user is not None:
                lookup_username = matched_user.username
        else:
            matched_user = User.objects.filter(username__iexact=identifier).first()
            if matched_user is not None:
                lookup_username = matched_user.username

        user = authenticate(self.request, username=lookup_username, password=password)
        if user is None:
            raise ValidationError("Invalid email/username or password. Please verify your credentials.")

        if not user.is_active:
            raise ValidationError("This account has been deactivated. Contact an administrator.")

        if user.role != self.expected_role:
            portal_names = {
                User.Role.ADMIN: "Admin Login (/admin-login/)",
                User.Role.AGENT: "Support Agent Login (/agent-login/)",
                User.Role.USER: "User Login (/user-login/)",
            }
            log_security_event(
                event_type=SecurityLog.EventType.LOGIN_ROLE_MISMATCH,
                severity=SecurityLog.Severity.WARNING,
                request=self.request,
                actor=user,
                description=(
                    f"User '{user.username}' (role={user.role}) attempted to sign in "
                    f"on the {self.expected_role} portal."
                ),
            )
            raise ValidationError(
                f"Access denied for this portal. Please sign in using the {portal_names.get(user.role, 'appropriate portal')}."
            )

        self.user_cache = user
        return cleaned_data

    def get_user(self):
        return self.user_cache


class UserRegistrationForm(UserCreationForm):
    """Public self-registration form for standard USER accounts only."""

    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "First name"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Last name"}),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "name@company.com"}),
    )
    department = forms.CharField(
        max_length=100,
        required=False,
        initial="General",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Finance, Engineering, HR"}),
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "department", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"class": "form-control", "placeholder": "Choose a username"})
        self.fields["password1"].widget.attrs.update({"class": "form-control", "placeholder": "Minimum 8 characters"})
        self.fields["password2"].widget.attrs.update({"class": "form-control", "placeholder": "Confirm password"})

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("A user with that username already exists.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.department = self.cleaned_data.get("department") or "General"
        # Hardcode USER role server-side; never allow public privilege escalation
        user.role = User.Role.USER
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user


class CreateAgentForm(UserCreationForm):
    """Admin-only form to provision Support Agent accounts."""

    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "First name"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Last name"}),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "agent@helpdesk.local"}),
    )
    department = forms.CharField(
        max_length=100,
        required=False,
        initial="IT Support",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "IT Support"}),
    )
    specialty = forms.CharField(
        max_length=120,
        required=True,
        initial="General IT & Network Support",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Network & Security, Databases"}),
    )
    max_active_tickets = forms.IntegerField(
        min_value=1,
        max_value=100,
        initial=15,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "department", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"class": "form-control", "placeholder": "agent_username"})
        self.fields["password1"].widget.attrs.update({"class": "form-control", "placeholder": "Strong temporary password"})
        self.fields["password2"].widget.attrs.update({"class": "form-control", "placeholder": "Confirm password"})

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("A user with that username already exists.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("A user with this email already exists.")
        return email

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.department = self.cleaned_data.get("department") or "IT Support"
        user.role = User.Role.AGENT
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
            SupportAgentProfile.objects.create(
                user=user,
                specialty=self.cleaned_data["specialty"],
                max_active_tickets=self.cleaned_data["max_active_tickets"],
                is_available=True,
            )
        return user


class ProfileUpdateForm(forms.ModelForm):
    """Self-service profile update form (never exposes role or staff flags)."""

    class Meta:
        model = User
        fields = ("first_name", "last_name", "department", "phone", "job_title")
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "department": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "job_title": forms.TextInput(attrs={"class": "form-control"}),
        }

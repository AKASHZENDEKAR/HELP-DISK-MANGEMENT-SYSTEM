"""Authentication views for Admin, User, and Support Agent portals."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.forms import ProfileUpdateForm, RoleLoginForm, UserRegistrationForm
from accounts.models import User
from security.models import SecurityLog
from security.services import log_security_event


def _handle_role_login(request, expected_role: str, template_name: str, portal_title: str):
    """Shared server-verified login handler for the three separate portals."""
    if request.user.is_authenticated:
        return redirect(request.user.dashboard_url_name)

    if request.method == "POST":
        form = RoleLoginForm(request=request, expected_role=expected_role, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.display_name}!")
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(user.dashboard_url_name)
    else:
        form = RoleLoginForm(request=request, expected_role=expected_role)

    return render(
        request,
        template_name,
        {
            "form": form,
            "portal_title": portal_title,
            "expected_role": expected_role,
            "next": request.GET.get("next", ""),
        },
    )


def admin_login_view(request):
    """Dedicated administrator login portal (/admin-login/)."""
    return _handle_role_login(
        request,
        expected_role=User.Role.ADMIN,
        template_name="accounts/admin_login.html",
        portal_title="Administrator Portal",
    )


def user_login_view(request):
    """Dedicated employee / customer login portal (/user-login/)."""
    return _handle_role_login(
        request,
        expected_role=User.Role.USER,
        template_name="accounts/user_login.html",
        portal_title="User Support Portal",
    )


def agent_login_view(request):
    """Dedicated support agent login portal (/agent-login/)."""
    return _handle_role_login(
        request,
        expected_role=User.Role.AGENT,
        template_name="accounts/agent_login.html",
        portal_title="Support Agent Workspace",
    )


def register_view(request):
    """Public registration portal restricted strictly to the USER role."""
    if request.user.is_authenticated:
        return redirect(request.user.dashboard_url_name)

    if request.method == "POST":
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save()
            except IntegrityError:
                form.add_error(None, "An account with this username or email already exists. Please sign in or choose another.")
            else:
                log_security_event(
                    event_type=SecurityLog.EventType.USER_REGISTERED,
                    severity=SecurityLog.Severity.INFO,
                    request=request,
                    actor=user,
                    description=f"New customer/employee account registered: '{user.username}'.",
                )
                messages.success(request, "Account created successfully! Please sign in to access your dashboard.")
                return redirect("accounts:user_login")
    else:
        form = UserRegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


@login_required
@require_http_methods(["POST"])
def logout_view(request):
    """CSRF-protected POST logout view."""
    logout(request)
    messages.info(request, "You have been securely signed out.")
    return redirect("dashboard:home")


@login_required
def profile_view(request):
    """Profile update view for authenticated users/agents/admins."""
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            if request.user.is_agent_role and hasattr(request.user, "agent_profile"):
                availability = request.POST.get("is_available") == "on"
                request.user.agent_profile.is_available = availability
                request.user.agent_profile.save(update_fields=["is_available"])
            log_security_event(
                event_type=SecurityLog.EventType.ACCOUNT_UPDATED,
                severity=SecurityLog.Severity.INFO,
                request=request,
                actor=request.user,
                description=f"User '{request.user.username}' updated their profile settings.",
            )
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile")
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, "accounts/profile.html", {"form": form})

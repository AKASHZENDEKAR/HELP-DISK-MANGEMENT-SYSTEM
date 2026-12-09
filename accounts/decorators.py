"""Role-Based Access Control (RBAC) decorators enforced strictly on the server."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import render

from accounts.models import User
from security.models import SecurityLog
from security.services import log_security_event


def role_required(*allowed_roles: str):
    """
    Ensure the authenticated user holds one of `allowed_roles`.

    Logs unauthorized access attempts to SecurityLog and returns HTTP 403
    (JSON for API endpoints, rendered 403 error template for HTML views).
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                if request.path.startswith("/api/") or "/api/" in request.path:
                    return JsonResponse({"error": "Authentication required."}, status=401)
                return redirect_to_login(request.get_full_path())

            if request.user.role not in allowed_roles:
                log_security_event(
                    event_type=SecurityLog.EventType.PERMISSION_DENIED,
                    severity=SecurityLog.Severity.WARNING,
                    request=request,
                    actor=request.user,
                    description=(
                        f"User '{request.user.username}' with role '{request.user.role}' "
                        f"attempted to access restricted path '{request.path}'."
                    ),
                    metadata={"allowed_roles": list(allowed_roles), "user_role": request.user.role},
                )
                if request.path.startswith("/api/") or "/api/" in request.path:
                    return JsonResponse({"error": "You do not have permission to perform this action."}, status=403)
                return HttpResponseForbidden(
                    render(
                        request,
                        "errors/403.html",
                        {"required_roles": allowed_roles},
                    ).content
                )

            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


def admin_required(view_func):
    return role_required(User.Role.ADMIN)(view_func)


def agent_required(view_func):
    return role_required(User.Role.AGENT)(view_func)


def user_required(view_func):
    return role_required(User.Role.USER)(view_func)


def agent_or_admin_required(view_func):
    return role_required(User.Role.AGENT, User.Role.ADMIN)(view_func)

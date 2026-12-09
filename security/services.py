"""
Security logging helpers and sensitive-data redaction utilities.

Never stores passwords, secret keys, API keys, or session/CSRF tokens in logs.
"""

from typing import Any

from security.models import SecurityLog

SENSITIVE_KEYS = {"password", "token", "secret", "api_key", "apikey", "authorization", "cookie", "csrf"}


def get_client_ip(request) -> str | None:
    """Extract the client IP address safely, respecting reverse-proxy X-Forwarded-For headers."""
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0].strip()
        if ip:
            return ip
    return request.META.get("REMOTE_ADDR") or None


def sanitize_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    """Remove any keys that look like credentials, tokens, or secrets before persisting."""
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        lowered = str(key).lower()
        if any(marker in lowered for marker in SENSITIVE_KEYS):
            cleaned[str(key)] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[str(key)] = sanitize_metadata(value)
        else:
            cleaned[str(key)] = str(value)[:300]
    return cleaned


def log_security_event(
    *,
    event_type: str,
    description: str,
    severity: str = SecurityLog.Severity.INFO,
    request=None,
    actor=None,
    actor_username: str = "",
    metadata: dict[str, Any] | None = None,
) -> SecurityLog | None:
    """Persist a SecurityLog row safely without breaking the primary request flow."""
    resolved_actor = actor
    if resolved_actor is None and request is not None:
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            resolved_actor = user

    resolved_username = actor_username
    if not resolved_username and resolved_actor is not None:
        resolved_username = getattr(resolved_actor, "username", "")

    ip_address = get_client_ip(request)
    user_agent = (request.META.get("HTTP_USER_AGENT", "")[:255]) if request is not None else ""
    path = (request.path[:255]) if request is not None else ""

    try:
        return SecurityLog.objects.create(
            actor=resolved_actor,
            actor_username=resolved_username[:150],
            event_type=event_type,
            severity=severity,
            ip_address=ip_address,
            user_agent=user_agent,
            path=path,
            description=description,
            metadata=sanitize_metadata(metadata),
        )
    except Exception:
        # Never raise from audit logging during migrations or exceptional DB states.
        return None

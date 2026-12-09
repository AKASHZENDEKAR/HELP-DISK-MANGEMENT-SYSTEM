"""Signal receivers connecting Django Auth & Django Axes events to SecurityLog."""

from axes.signals import user_locked_out
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from security.models import SecurityLog
from security.services import log_security_event


@receiver(user_logged_in)
def audit_user_logged_in(sender, request, user, **kwargs):
    log_security_event(
        event_type=SecurityLog.EventType.LOGIN_SUCCESS,
        severity=SecurityLog.Severity.INFO,
        request=request,
        actor=user,
        description=f"User '{user.username}' ({user.role}) signed in successfully.",
        metadata={"role": user.role},
    )


@receiver(user_logged_out)
def audit_user_logged_out(sender, request, user, **kwargs):
    if user is None:
        return
    log_security_event(
        event_type=SecurityLog.EventType.LOGOUT,
        severity=SecurityLog.Severity.INFO,
        request=request,
        actor=user,
        description=f"User '{user.username}' signed out.",
    )


@receiver(user_login_failed)
def audit_user_login_failed(sender, credentials, request=None, **kwargs):
    username = ""
    if isinstance(credentials, dict):
        username = str(credentials.get("username", ""))[:150]
    log_security_event(
        event_type=SecurityLog.EventType.LOGIN_FAILED,
        severity=SecurityLog.Severity.WARNING,
        request=request,
        actor_username=username,
        description=f"Failed login attempt for identifier '{username or 'unknown'}'.",
    )


@receiver(user_locked_out)
def audit_user_locked_out(sender, request, username=None, ip_address=None, **kwargs):
    log_security_event(
        event_type=SecurityLog.EventType.LOGIN_LOCKED,
        severity=SecurityLog.Severity.CRITICAL,
        request=request,
        actor_username=str(username or "")[:150],
        description=f"Brute-force protection locked out '{username or 'unknown'}' from IP {ip_address or 'unknown'}.",
        metadata={"ip_address": ip_address or ""},
    )

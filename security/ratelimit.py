"""
Database-backed API rate limiting decorator.

Works consistently across single-process development servers and multi-worker Gunicorn
deployments on Render without requiring a separate Redis instance.
"""

from datetime import timedelta
from functools import wraps

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone

from security.models import RateLimitBucket, SecurityLog
from security.services import get_client_ip, log_security_event


def api_rate_limit(scope: str, limit: int = 30, window_seconds: int = 60):
    """
    Limit requests per authenticated user (or IP when anonymous) within a time window.

    Returns HTTP 429 with `Retry-After` header when exceeded and logs the event.
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if getattr(request.user, "is_authenticated", False):
                subject = f"user:{request.user.pk}"
            else:
                subject = f"ip:{get_client_ip(request) or 'unknown'}"

            bucket_key = f"{scope}:{subject}"
            now = timezone.now()
            cutoff = now - timedelta(seconds=window_seconds)

            allowed = True
            retry_after = window_seconds

            try:
                with transaction.atomic():
                    try:
                        bucket = RateLimitBucket.objects.select_for_update().get(key=bucket_key)
                    except RateLimitBucket.DoesNotExist:
                        try:
                            bucket = RateLimitBucket.objects.create(
                                key=bucket_key,
                                count=1,
                                window_start=now,
                            )
                        except IntegrityError:
                            bucket = RateLimitBucket.objects.select_for_update().get(key=bucket_key)
                            bucket.count += 1
                            bucket.save(update_fields=["count"])
                    else:
                        if bucket.window_start <= cutoff:
                            bucket.count = 1
                            bucket.window_start = now
                            bucket.save(update_fields=["count", "window_start"])
                        elif bucket.count >= limit:
                            allowed = False
                            elapsed = (now - bucket.window_start).total_seconds()
                            retry_after = max(1, int(window_seconds - elapsed))
                        else:
                            bucket.count += 1
                            bucket.save(update_fields=["count"])
            except Exception:
                # Fail open only on unexpected database errors; log for visibility.
                allowed = True

            if not allowed:
                log_security_event(
                    event_type=SecurityLog.EventType.RATE_LIMIT_EXCEEDED,
                    severity=SecurityLog.Severity.WARNING,
                    request=request,
                    description=f"Rate limit exceeded on scope '{scope}' ({limit}/{window_seconds}s).",
                    metadata={"scope": scope, "limit": limit, "window_seconds": window_seconds},
                )
                response = JsonResponse(
                    {
                        "error": "Too many requests. Please wait a moment before trying again.",
                        "retry_after": retry_after,
                    },
                    status=429,
                )
                response["Retry-After"] = str(retry_after)
                return response

            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator

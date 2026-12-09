"""Custom security headers middleware complementing Django SecurityMiddleware and CSP."""

from django.utils.deprecation import MiddlewareMixin


class SecurityHeadersMiddleware(MiddlewareMixin):
    """Add defense-in-depth HTTP headers and disable proxy caching on authenticated dashboards."""

    PROTECTED_PREFIXES = ("/dashboard/", "/admin-panel/", "/user-panel/", "/agent-panel/", "/tickets/", "/reports/", "/chatbot/", "/notifications/")

    def process_response(self, request, response):
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")

        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            if request.path.startswith(self.PROTECTED_PREFIXES):
                response.setdefault("Cache-Control", "no-store, private")
        return response

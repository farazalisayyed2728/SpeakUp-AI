import re
import uuid

from django.conf import settings

from .context import request_id_var

_SAFE_ID = re.compile(r"^[A-Za-z0-9._\-]{8,64}$")


class RequestIDMiddleware:
    """Attach a correlation id to every request/response/log line.

    An incoming X-Request-ID is reused only if it looks safe; otherwise we mint one,
    so clients cannot inject junk into logs.
    """

    header = "X-Request-ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(self.header, "")
        rid = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        request.request_id = rid
        token = request_id_var.set(rid)
        try:
            response = self.get_response(request)
        finally:
            request_id_var.reset(token)
        response[self.header] = rid
        return response


class SecurityHeadersMiddleware:
    """Add browser security headers and a conservative CSP."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault(
            "Permissions-Policy",
            "camera=(self), microphone=(self), geolocation=(), payment=(), usb=(), bluetooth=()",
        )
        response.setdefault(
            "Referrer-Policy",
            getattr(settings, "SECURE_REFERRER_POLICY", "same-origin"),
        )
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.setdefault("X-Permitted-Cross-Domain-Policies", "none")

        # Alpine.js currently requires unsafe-eval. This is intentionally feature-flagged
        # so a CSP-compatible Alpine build can replace it later.
        allow_eval = getattr(settings, "CSP_ALLOW_UNSAFE_EVAL", True)
        script_src = "'self'" + (" 'unsafe-eval'" if allow_eval else "")
        csp = (
            "default-src 'self'; "
            f"script-src {script_src}; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "media-src 'self' blob:; "
            "worker-src 'self' blob:; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "object-src 'none'"
        )
        header = (
            "Content-Security-Policy-Report-Only"
            if getattr(settings, "CSP_REPORT_ONLY", False)
            else "Content-Security-Policy"
        )
        response.setdefault(header, csp)
        return response

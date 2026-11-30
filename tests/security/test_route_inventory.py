from django.urls import URLResolver, get_resolver

PUBLIC_PATTERNS = (
    "/",
    "/accounts/register/",
    "/privacy/",
    "/terms/",
    "/support/",
    "/accounts/check-email/",
    "/accounts/verify/",
    "/accounts/login/",
    "/accounts/password/",
    "/health/",
)
STAFF_PATTERNS = ("/admin/",)
LOGIN_PATTERNS = (
    "/dashboard/",
    "/practice/",
    "/profiles/",
    "/profile/",
    "/settings/",
    "/notifications/",
    "/recordings/",
    "/analysis/",
    "/progress/",
    "/accounts/logout/",
    "/accounts/password/change/",
    "/accounts/delete/",
)


def _walk_urls(patterns=None, prefix=""):
    patterns = patterns or get_resolver().url_patterns
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            yield from _walk_urls(pattern.url_patterns, route)
        else:
            yield "/" + route.lstrip("/")


def _classification(route):
    if route == "/":
        return "public"
    for prefix in PUBLIC_PATTERNS[1:]:
        if route.startswith(prefix):
            return "public"
    for prefix in STAFF_PATTERNS:
        if route.startswith(prefix):
            return "staff"
    for prefix in LOGIN_PATTERNS:
        if route.startswith(prefix):
            return "login"
    return None


def test_every_project_route_is_classified():
    unclassified = [route for route in _walk_urls() if _classification(route) is None]
    assert unclassified == [], f"Unclassified routes: {unclassified}"

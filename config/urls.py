from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("apps.core.urls")),
    path("", include(("apps.profiles.urls", "profiles"), namespace="profiles")),
    path("practice/", include("apps.practice_sessions.urls")),
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path(
        "notifications/",
        include(("apps.notifications.urls", "notifications"), namespace="notifications"),
    ),
    path("", include(("apps.analytics.urls", "analytics"), namespace="analytics")),
    path("recordings/", include(("apps.recordings.urls", "recordings"), namespace="recordings")),
    path("analysis/", include(("apps.analysis.urls", "analysis"), namespace="analysis")),
]

handler400 = "apps.core.views.bad_request"
handler403 = "apps.core.views.permission_denied"
handler404 = "apps.core.views.page_not_found"
handler429 = "apps.core.views.rate_limited"
handler500 = "apps.core.views.server_error"

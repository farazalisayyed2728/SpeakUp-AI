from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("apps.core.urls")),
    path("", include(("apps.profiles.urls", "profiles"), namespace="profiles")),
    path("practice/", include("apps.practice_sessions.urls")),
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("notifications/", include(("apps.notifications.urls", "notifications"), namespace="notifications")),
    path("", include(("apps.analytics.urls", "analytics"), namespace="analytics")),
    path("recordings/", include(("apps.recordings.urls", "recordings"), namespace="recordings")),
    path("analysis/", include(("apps.analysis.urls", "analysis"), namespace="analysis")),
]

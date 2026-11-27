from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("apps.core.urls")),
    path("", include(("apps.profiles.urls", "profiles"), namespace="profiles")),
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
]

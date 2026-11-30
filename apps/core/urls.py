from django.urls import path

from . import health, views

app_name = "core"

urlpatterns = [
    path("", views.LandingView.as_view(), name="landing"),
    path("privacy/", views.privacy, name="privacy"),
    path("terms/", views.terms, name="terms"),
    path("support/", views.support, name="support"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/recent-sessions/", views.recent_sessions, name="recent-sessions"),
    path("health/live/", health.live, name="health-live"),
    path("health/ready/", health.ready, name="health-ready"),
]

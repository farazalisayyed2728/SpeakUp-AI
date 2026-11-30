from django.urls import path

from . import views

app_name = "analysis"

urlpatterns = [
    path("consent/", views.consent_view, name="consent"),
    path("sessions/<int:session_id>/start/", views.start_view, name="start"),
    path(
        "sessions/<int:session_id>/request/",
        views.request_session_analysis_view,
        name="request",
    ),
    path("<int:job_id>/", views.result_view, name="result"),
    path("<int:job_id>/status/", views.status_view, name="status"),
    path("<int:job_id>/retry/", views.retry_view, name="retry"),
]

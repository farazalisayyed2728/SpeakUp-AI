from django.urls import path

from . import views

app_name = "recordings"

urlpatterns = [
    path("consent/", views.consent_view, name="consent"),
    path("sessions/<int:session_id>/start/", views.start_recording_view, name="start"),
    path("sessions/<int:session_id>/upload/", views.upload_view, name="upload"),
    path("<int:artifact_id>/play/", views.play_view, name="play"),
    path("<int:artifact_id>/delete/", views.delete_view, name="delete"),
    path("delete-all/", views.delete_all_view, name="delete-all"),
]

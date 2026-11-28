from django.urls import path

from . import views

app_name = "practice"

urlpatterns = [
    path("", views.mode_list, name="modes"),
    path("history/", views.history, name="history"),
    path("history/<int:session_id>/", views.detail, name="detail"),
    path("<slug:mode_slug>/setup/", views.setup, name="setup"),
    path("sessions/<int:session_id>/", views.room, name="room"),
    path("sessions/<int:session_id>/actions/", views.session_action, name="action"),
    path("sessions/<int:session_id>/answer/", views.answer_autosave, name="autosave"),
    path("sessions/<int:session_id>/delete/", views.delete, name="delete"),
]

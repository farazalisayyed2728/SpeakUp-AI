from django.urls import path

from . import views

app_name = "analytics"

urlpatterns = [
    path("progress/", views.progress_view, name="progress"),
    path("progress/achievements/", views.achievements_view, name="achievements"),
]

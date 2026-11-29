from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.notifications_view, name="list"),
    path("unread-count/", views.unread_count_view, name="unread-count"),
    path("mark-all-read/", views.mark_all_read_view, name="mark-all-read"),
    path("<int:notification_id>/read/", views.mark_read_view, name="mark-read"),
    path("unsubscribe/<str:token>/", views.unsubscribe_confirm_view, name="unsubscribe-confirm"),
]

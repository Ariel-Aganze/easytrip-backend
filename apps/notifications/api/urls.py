from django.urls import path

from .views import NotificationListView, NotificationPreferenceView

app_name = "notifications"

urlpatterns = [
    path("", NotificationListView.as_view(), name="list"),
    path("preferences/", NotificationPreferenceView.as_view(), name="preferences"),
]

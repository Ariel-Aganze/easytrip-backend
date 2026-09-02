from django.urls import path

from .views import TripManifestView

app_name = "ticketing_operator"

urlpatterns = [
    path("trips/<uuid:trip_id>/manifest/", TripManifestView.as_view(), name="manifest"),
]

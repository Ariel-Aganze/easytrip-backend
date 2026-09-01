# 📄 apps/bookings/api/public_urls.py   → NEW FILE  (public seat map)
from django.urls import path

from .views import TripSeatMapView

app_name = "bookings_public"

urlpatterns = [
    path("trips/<uuid:trip_id>/seat-map/", TripSeatMapView.as_view(), name="seat-map"),
]

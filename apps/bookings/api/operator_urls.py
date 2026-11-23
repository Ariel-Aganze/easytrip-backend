from django.urls import path

from .operator_views import OperatorBookingListView, TripBookingsView

app_name = "bookings_operator"

urlpatterns = [
    path("bookings/", OperatorBookingListView.as_view(), name="list"),
    path("trips/<uuid:trip_id>/bookings/", TripBookingsView.as_view(), name="trip-bookings"),
]

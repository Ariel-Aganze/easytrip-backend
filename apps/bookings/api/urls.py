from django.urls import path

from .views import BookingCancelView, BookingDetailView, BookingListCreateView

app_name = "bookings"

urlpatterns = [
    path("", BookingListCreateView.as_view(), name="list-create"),
    path("<uuid:pk>/", BookingDetailView.as_view(), name="detail"),
    path("<uuid:pk>/cancel/", BookingCancelView.as_view(), name="cancel"),
]

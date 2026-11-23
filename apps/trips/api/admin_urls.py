from django.urls import path

from .admin_views import AdminTripCancelView, AdminTripDetailView, AdminTripListView

app_name = "trips_admin"

urlpatterns = [
    path("", AdminTripListView.as_view(), name="list"),
    path("<uuid:pk>/", AdminTripDetailView.as_view(), name="detail"),
    path("<uuid:pk>/cancel/", AdminTripCancelView.as_view(), name="cancel"),
]

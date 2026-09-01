from django.urls import path

from .views import TripDetailView, TripSearchView

app_name = "trips"

urlpatterns = [
    path("search/", TripSearchView.as_view(), name="search"),
    path("<uuid:pk>/", TripDetailView.as_view(), name="detail"),
]

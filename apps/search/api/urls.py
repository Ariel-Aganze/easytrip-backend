from django.urls import path

from .views import TripSearchView

app_name = "search"

urlpatterns = [path("trips/", TripSearchView.as_view(), name="trips")]

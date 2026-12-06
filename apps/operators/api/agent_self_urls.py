from django.urls import path

from apps.trips.api.agent_views import AgentTripListView

from .views import MyOperatorsView

app_name = "agent"

urlpatterns = [
    path("operators/", MyOperatorsView.as_view(), name="operators"),
    path("trips/", AgentTripListView.as_view(), name="trips"),
]

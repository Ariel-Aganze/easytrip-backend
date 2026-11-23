from django.urls import path

from .admin_views import (
    AdminVehicleDetailView,
    AdminVehicleListView,
    AdminVehicleReinstateView,
    AdminVehicleSuspendView,
    AdminVehicleUnverifyView,
    AdminVehicleVerifyView,
)

app_name = "fleet_admin"

urlpatterns = [
    path("", AdminVehicleListView.as_view(), name="list"),
    path("<uuid:pk>/", AdminVehicleDetailView.as_view(), name="detail"),
    path("<uuid:pk>/verify/", AdminVehicleVerifyView.as_view(), name="verify"),
    path("<uuid:pk>/unverify/", AdminVehicleUnverifyView.as_view(), name="unverify"),
    path("<uuid:pk>/suspend/", AdminVehicleSuspendView.as_view(), name="suspend"),
    path("<uuid:pk>/reinstate/", AdminVehicleReinstateView.as_view(), name="reinstate"),
]

from rest_framework.routers import DefaultRouter

from .views import DriverViewSet, VehicleTypeViewSet, VehicleViewSet

app_name = "fleet"

router = DefaultRouter()
router.register("vehicle-types", VehicleTypeViewSet, basename="vehicle-type")
router.register("vehicles", VehicleViewSet, basename="vehicle")
router.register("drivers", DriverViewSet, basename="driver")

urlpatterns = router.urls

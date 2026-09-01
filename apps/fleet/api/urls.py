from rest_framework.routers import DefaultRouter

from .views import VehicleTypeViewSet, VehicleViewSet

app_name = "fleet"

router = DefaultRouter()
router.register("vehicle-types", VehicleTypeViewSet, basename="vehicle-type")
router.register("vehicles", VehicleViewSet, basename="vehicle")

urlpatterns = router.urls

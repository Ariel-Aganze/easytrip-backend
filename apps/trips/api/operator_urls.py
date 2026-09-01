from rest_framework.routers import DefaultRouter

from .views import TripManagementViewSet

app_name = "trips_operator"

router = DefaultRouter()
router.register("trips", TripManagementViewSet, basename="operator-trip")

urlpatterns = router.urls

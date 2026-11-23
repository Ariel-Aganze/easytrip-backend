from rest_framework.routers import DefaultRouter

from .admin_views import AdminExchangeRateViewSet

app_name = "geo_admin"

router = DefaultRouter()
router.register("exchange-rates", AdminExchangeRateViewSet, basename="exchange-rate")

urlpatterns = router.urls

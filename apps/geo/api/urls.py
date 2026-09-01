from rest_framework.routers import DefaultRouter

from .views import CityViewSet, CountryViewSet, CurrencyViewSet

app_name = "geo"

router = DefaultRouter()
router.register("currencies", CurrencyViewSet, basename="currency")
router.register("countries", CountryViewSet, basename="country")
router.register("cities", CityViewSet, basename="city")

urlpatterns = router.urls

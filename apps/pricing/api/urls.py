from rest_framework.routers import DefaultRouter

from .views import CommissionRuleViewSet

app_name = "pricing_admin"

router = DefaultRouter()
router.register("commission-rules", CommissionRuleViewSet, basename="commission-rule")

urlpatterns = router.urls

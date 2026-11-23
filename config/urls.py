from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def health(_request):
    """Liveness probe for Render / load balancers."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    # API schema + interactive docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("api/v1/auth/", include("apps.accounts.api.urls")),
    path("api/v1/geo/", include("apps.geo.api.urls")),
    path("api/v1/operators/", include("apps.operators.api.urls")),
    path("api/v1/admin/operators/", include("apps.operators.api.admin_urls")),
    path("api/v1/fleet/", include("apps.fleet.api.urls")),
    path("api/v1/routing/", include("apps.routing.api.urls")),
    path("api/v1/operator/", include("apps.trips.api.operator_urls")),
    path("api/v1/trips/", include("apps.trips.api.public_urls")),
    path("api/v1/admin/", include("apps.pricing.api.urls")),
    path("api/v1/bookings/", include("apps.bookings.api.urls")),
    path("api/v1/", include("apps.bookings.api.public_urls")),
    path("api/v1/payments/", include("apps.payments.api.urls")),
    path("api/v1/tickets/", include("apps.ticketing.api.urls")),
    path("api/v1/operator/", include("apps.ticketing.api.operator_urls")),
    path("api/v1/refunds/", include("apps.refunds.api.urls")),
    path("api/v1/admin/refunds/", include("apps.refunds.api.admin_urls")),
    path("api/v1/reviews/", include("apps.ratings.api.urls")),
    path("api/v1/operators/", include("apps.ratings.api.public_urls")),
    path("api/v1/notifications/", include("apps.notifications.api.urls")),
    path("api/v1/search/", include("apps.search.api.urls")),
    path("api/v1/operator/", include("apps.dashboards.api.operator_urls")),
    path("api/v1/operator/", include("apps.bookings.api.operator_urls")),
    path("api/v1/operator/", include("apps.payments.api.operator_urls")),
    path("api/v1/operator/", include("apps.ratings.api.operator_urls")),
    path("api/v1/operator/", include("apps.refunds.api.operator_urls")),
    path("api/v1/admin/", include("apps.dashboards.api.admin_urls")),
    path("api/v1/operator/agents/", include("apps.operators.api.agent_urls")),
    path("api/v1/agent/", include("apps.operators.api.agent_self_urls")),
    path("api/v1/admin/", include("apps.audit.api.urls")),
    path("api/v1/admin/users/", include("apps.accounts.api.admin_urls")),
    path("api/v1/admin/vehicles/", include("apps.fleet.api.admin_urls")),
    path("api/v1/admin/trips/", include("apps.trips.api.admin_urls")),
    path("api/v1/admin/", include("apps.payments.api.admin_urls")),
    path("api/v1/admin/", include("apps.geo.api.admin_urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

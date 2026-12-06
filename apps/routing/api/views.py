from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework.exceptions import NotFound
from rest_framework.viewsets import ModelViewSet

from apps.operators.selectors import get_operator_for_user

from .. import services
from ..models import Route
from ..selectors import routes_for_user
from .serializers import RouteSerializer


class RouteViewSet(ModelViewSet):
    queryset = Route.objects.none()  # schema hint; get_queryset() scopes per user
    serializer_class = RouteSerializer

    def _operator(self):
        operator = get_operator_for_user(self.request.user)
        if operator is None:
            raise NotFound(_("You do not have an operator profile."))
        return operator

    def get_queryset(self):
        return routes_for_user(self.request.user)

    def perform_create(self, serializer):
        serializer.instance = services.create_route(
            operator=self._operator(), **serializer.validated_data
        )

    def perform_update(self, serializer):
        serializer.instance = services.update_route(
            route=serializer.instance, **serializer.validated_data
        )

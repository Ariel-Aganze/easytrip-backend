from __future__ import annotations

from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsAdministrator
from apps.operators.selectors import get_operator_for_user

from .. import services


class OperatorDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        operator = get_operator_for_user(request.user)
        if operator is None:
            raise NotFound("You do not have an operator profile.")
        return Response(services.operator_dashboard(operator))


class AdminDashboardView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        return Response(services.admin_dashboard())

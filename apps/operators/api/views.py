from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsAdministrator

from .. import services
from ..models import Operator
from ..selectors import get_operator_for_user, operators_by_status
from .serializers import (
    OperatorAdminSerializer,
    OperatorDocumentSerializer,
    OperatorDocumentUploadSerializer,
    OperatorSerializer,
    PayoutAccountSerializer,
    RejectSerializer,
)


def _my_operator(request) -> Operator:
    operator = get_operator_for_user(request.user)
    if operator is None:
        raise NotFound("You do not have an operator profile yet.")
    return operator


# --- Operator self-service --------------------------------------------------
class OperatorCreateView(APIView):
    def post(self, request):
        serializer = OperatorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        operator = services.create_operator(user=request.user, **serializer.validated_data)
        return Response(OperatorSerializer(operator).data, status=status.HTTP_201_CREATED)


class OperatorMeView(APIView):
    def get(self, request):
        return Response(OperatorSerializer(_my_operator(request)).data)

    def patch(self, request):
        operator = _my_operator(request)
        serializer = OperatorSerializer(operator, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        operator = services.update_operator(operator=operator, **serializer.validated_data)
        return Response(OperatorSerializer(operator).data)


class OperatorSubmitView(APIView):
    def post(self, request):
        operator = services.submit_operator_for_review(operator=_my_operator(request))
        return Response(OperatorSerializer(operator).data)


class OperatorDocumentsView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        return Response(
            OperatorDocumentSerializer(_my_operator(request).documents.all(), many=True).data
        )

    def post(self, request):
        serializer = OperatorDocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = services.add_document(
            operator=_my_operator(request), **serializer.validated_data
        )
        return Response(OperatorDocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class PayoutAccountsView(APIView):
    def get(self, request):
        return Response(
            PayoutAccountSerializer(_my_operator(request).payout_accounts.all(), many=True).data
        )

    def post(self, request):
        serializer = PayoutAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = services.add_payout_account(
            operator=_my_operator(request), **serializer.validated_data
        )
        return Response(PayoutAccountSerializer(account).data, status=status.HTTP_201_CREATED)


# --- Administrator ----------------------------------------------------------
class AdminOperatorListView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        qs = operators_by_status(request.query_params.get("status"))
        return Response(OperatorSerializer(qs, many=True).data)


class AdminOperatorDetailView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request, pk):
        operator = get_object_or_404(Operator, pk=pk)
        return Response(OperatorAdminSerializer(operator, context={"request": request}).data)


class AdminOperatorApproveView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        operator = services.approve_operator(
            operator=get_object_or_404(Operator, pk=pk), admin=request.user
        )
        return Response(OperatorSerializer(operator).data)


class AdminOperatorRejectView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        serializer = RejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        operator = services.reject_operator(
            operator=get_object_or_404(Operator, pk=pk),
            admin=request.user,
            reason=serializer.validated_data["reason"],
        )
        return Response(OperatorSerializer(operator).data)


class AdminOperatorSuspendView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        operator = services.suspend_operator(
            operator=get_object_or_404(Operator, pk=pk), admin=request.user
        )
        return Response(OperatorSerializer(operator).data)


class AdminOperatorReactivateView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        operator = services.reactivate_operator(
            operator=get_object_or_404(Operator, pk=pk), admin=request.user
        )
        return Response(OperatorSerializer(operator).data)

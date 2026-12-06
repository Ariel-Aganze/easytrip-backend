from __future__ import annotations

from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.common.permissions import IsAdministrator

from .. import services
from ..models import AgentMembership, Operator, OperatorDocument
from ..selectors import (
    agents_for_operator,
    get_operator_for_user,
    operators_by_status,
    operators_for_agent,
)
from .serializers import (
    AddAgentSerializer,
    AgentMembershipSerializer,
    OperatorAdminSerializer,
    OperatorDocumentAdminSerializer,
    OperatorDocumentSerializer,
    OperatorDocumentUploadSerializer,
    OperatorSerializer,
    PayoutAccountSerializer,
    RejectSerializer,
)


def _my_operator(request) -> Operator:
    operator = get_operator_for_user(request.user)
    if operator is None:
        raise NotFound(_("You do not have an operator profile yet."))
    return operator


# --- Operator self-service --------------------------------------------------
class OperatorCreateView(APIView):
    @extend_schema(request=OperatorSerializer, responses={201: OperatorSerializer})
    def post(self, request):
        serializer = OperatorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        operator = services.create_operator(user=request.user, **serializer.validated_data)
        return Response(OperatorSerializer(operator).data, status=status.HTTP_201_CREATED)


class OperatorMeView(APIView):
    @extend_schema(responses=OperatorSerializer)
    def get(self, request):
        return Response(OperatorSerializer(_my_operator(request)).data)

    @extend_schema(request=OperatorSerializer, responses=OperatorSerializer)
    def patch(self, request):
        operator = _my_operator(request)
        serializer = OperatorSerializer(operator, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        operator = services.update_operator(operator=operator, **serializer.validated_data)
        return Response(OperatorSerializer(operator).data)


class OperatorSubmitView(APIView):
    @extend_schema(request=None, responses=OperatorSerializer)
    def post(self, request):
        operator = services.submit_operator_for_review(operator=_my_operator(request))
        return Response(OperatorSerializer(operator).data)


class OperatorDocumentsView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(responses=OperatorDocumentSerializer(many=True))
    def get(self, request):
        return Response(
            OperatorDocumentSerializer(_my_operator(request).documents.all(), many=True).data
        )

    @extend_schema(
        request=OperatorDocumentUploadSerializer, responses={201: OperatorDocumentSerializer}
    )
    def post(self, request):
        serializer = OperatorDocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = services.add_document(
            operator=_my_operator(request), **serializer.validated_data
        )
        return Response(OperatorDocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class PayoutAccountsView(APIView):
    @extend_schema(responses=PayoutAccountSerializer(many=True))
    def get(self, request):
        return Response(
            PayoutAccountSerializer(_my_operator(request).payout_accounts.all(), many=True).data
        )

    @extend_schema(request=PayoutAccountSerializer, responses={201: PayoutAccountSerializer})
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

    @extend_schema(responses=OperatorSerializer(many=True))
    def get(self, request):
        qs = operators_by_status(request.query_params.get("status"))
        return Response(OperatorSerializer(qs, many=True).data)


class AdminOperatorDetailView(APIView):
    permission_classes = [IsAdministrator]

    @extend_schema(responses=OperatorAdminSerializer)
    def get(self, request, pk):
        operator = get_object_or_404(Operator, pk=pk)
        return Response(OperatorAdminSerializer(operator, context={"request": request}).data)


class AdminOperatorApproveView(APIView):
    permission_classes = [IsAdministrator]

    @extend_schema(request=None, responses=OperatorSerializer)
    def post(self, request, pk):
        operator = services.approve_operator(
            operator=get_object_or_404(Operator, pk=pk), admin=request.user
        )
        audit(action="operator.approve", target=operator, request=request)
        return Response(OperatorSerializer(operator).data)


class AdminOperatorRejectView(APIView):
    permission_classes = [IsAdministrator]

    @extend_schema(request=RejectSerializer, responses=OperatorSerializer)
    def post(self, request, pk):
        serializer = RejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        operator = services.reject_operator(
            operator=get_object_or_404(Operator, pk=pk),
            admin=request.user,
            reason=serializer.validated_data["reason"],
        )
        audit(
            action="operator.reject",
            target=operator,
            request=request,
            reason=serializer.validated_data["reason"],
        )
        return Response(OperatorSerializer(operator).data)


class AdminOperatorSuspendView(APIView):
    permission_classes = [IsAdministrator]

    @extend_schema(request=None, responses=OperatorSerializer)
    def post(self, request, pk):
        operator = services.suspend_operator(
            operator=get_object_or_404(Operator, pk=pk), admin=request.user
        )
        audit(action="operator.suspend", target=operator, request=request)
        return Response(OperatorSerializer(operator).data)


class AdminOperatorReactivateView(APIView):
    permission_classes = [IsAdministrator]

    @extend_schema(request=None, responses=OperatorSerializer)
    def post(self, request, pk):
        operator = services.reactivate_operator(
            operator=get_object_or_404(Operator, pk=pk), admin=request.user
        )
        audit(action="operator.reactivate", target=operator, request=request)
        return Response(OperatorSerializer(operator).data)


class AgentListCreateView(APIView):
    @extend_schema(responses=AgentMembershipSerializer(many=True))
    def get(self, request):
        return Response(
            AgentMembershipSerializer(agents_for_operator(_my_operator(request)), many=True).data
        )

    @extend_schema(request=AddAgentSerializer, responses={201: AgentMembershipSerializer})
    def post(self, request):
        serializer = AddAgentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = services.add_agent(
            operator=_my_operator(request),
            phone_number=serializer.validated_data["phone_number"],
            added_by=request.user,
        )
        return Response(AgentMembershipSerializer(membership).data, status=status.HTTP_201_CREATED)


class AgentRevokeView(APIView):
    @extend_schema(request=None, responses=AgentMembershipSerializer)
    def post(self, request, pk):
        membership = get_object_or_404(AgentMembership, pk=pk)
        membership = services.revoke_agent(operator=_my_operator(request), membership=membership)
        return Response(AgentMembershipSerializer(membership).data)


class MyOperatorsView(APIView):
    """For an agent: which operators they may act for."""

    @extend_schema(responses=OperatorSerializer(many=True))
    def get(self, request):
        return Response(OperatorSerializer(operators_for_agent(request.user), many=True).data)


class AdminDocumentReviewView(APIView):
    """POST /admin/operators/{id}/documents/{doc_id}/approve|reject/ {"note": "..."}"""

    serializer_class = OperatorDocumentAdminSerializer
    permission_classes = [IsAdministrator]
    approve = True

    def post(self, request, pk, doc_id):
        document = get_object_or_404(OperatorDocument, pk=doc_id, operator_id=pk)
        document = services.review_document(
            document=document, approve=self.approve, note=request.data.get("note", "")
        )
        audit(
            action="document.approve" if self.approve else "document.reject",
            target=document.operator,
            request=request,
            document=str(document.id),
            document_type=document.document_type,
            note=document.note,
        )
        return Response(OperatorDocumentAdminSerializer(document).data)


class AdminDocumentApproveView(AdminDocumentReviewView):
    approve = True


class AdminDocumentRejectView(AdminDocumentReviewView):
    approve = False

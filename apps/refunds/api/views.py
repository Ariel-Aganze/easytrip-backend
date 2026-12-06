from __future__ import annotations

from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.bookings.models import Booking
from apps.common.exceptions import ApplicationError
from apps.common.permissions import IsAdministrator

from .. import services
from ..models import Refund
from .serializers import RefundAdminSerializer, RefundRequestSerializer, RefundSerializer


def _own_bookings(user):
    return Booking.objects.filter(customer=user).select_related("trip", "currency")


class RefundRequestView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=RefundRequestSerializer, responses={201: RefundSerializer})
    def post(self, request):
        serializer = RefundRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = get_object_or_404(
            _own_bookings(request.user), pk=serializer.validated_data["booking"].id
        )
        refund = services.request_refund(
            booking=booking, reason=serializer.validated_data.get("reason", "")
        )
        return Response(RefundSerializer(refund).data, status=status.HTTP_201_CREATED)


class RefundQuoteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        booking_id = request.query_params.get("booking")
        if not booking_id:
            raise ValidationError(_("booking is required."))
        booking = get_object_or_404(_own_bookings(request.user), pk=booking_id)
        return Response(services.compute_refund(booking=booking))


class RefundDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RefundSerializer

    def get_queryset(self):
        return Refund.objects.filter(booking__customer=self.request.user).select_related("currency")


class AdminRefundListView(ListAPIView):
    """GET /admin/refunds/?status=&kind="""

    permission_classes = [IsAdministrator]
    serializer_class = RefundAdminSerializer

    def get_queryset(self):
        qs = Refund.objects.select_related("currency").all()
        params = self.request.query_params
        if status := params.get("status"):
            qs = qs.filter(status=status)
        if kind := params.get("kind"):
            qs = qs.filter(kind=kind)
        return qs


class AdminRefundRetryView(APIView):
    """POST /admin/refunds/{id}/retry/ — re-send a FAILED refund now."""

    serializer_class = RefundAdminSerializer
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        refund = get_object_or_404(Refund, pk=pk)
        if refund.status != Refund.Status.FAILED:
            raise ApplicationError(_("Only a failed refund can be retried."))
        refund = services.retry_refund(refund=refund)
        audit(action="refund.retry", target=refund, request=request, status=refund.status)
        return Response(RefundAdminSerializer(refund).data)

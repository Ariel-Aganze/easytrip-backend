from __future__ import annotations

import json

from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.generics import RetrieveAPIView, get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import Booking
from apps.common.throttling import WriteScopedRateThrottle

from .. import services
from ..models import Payment
from ..providers import get_provider
from .serializers import PaymentInitiateSerializer, PaymentSerializer


class PaymentInitiateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = "payment"

    @extend_schema(request=PaymentInitiateSerializer, responses={201: PaymentSerializer})
    def post(self, request):
        serializer = PaymentInitiateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = get_object_or_404(
            Booking.objects.filter(customer=request.user),
            pk=serializer.validated_data["booking"].id,
        )
        payment = services.initiate_payment(
            booking=booking,
            network=serializer.validated_data["network"],
            msisdn=serializer.validated_data["msisdn"],
        )
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class PaymentDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PaymentSerializer

    def get_queryset(self):
        return Payment.objects.filter(booking__customer=self.request.user).select_related(
            "currency"
        )


class PaymentWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []  # external caller, no JWT

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request, provider):
        prov = get_provider()
        signature = request.headers.get("X-Signature", "")
        if not prov.verify_webhook(body=request.body, signature=signature):
            return Response({"detail": "Invalid signature."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            payload = json.loads(request.body or b"{}")
        except ValueError:
            return Response({"detail": "Invalid payload."}, status=status.HTTP_400_BAD_REQUEST)
        data = prov.parse_webhook(payload)
        result = services.process_webhook(provider_name=provider, data=data)
        return Response(result, status=status.HTTP_200_OK)

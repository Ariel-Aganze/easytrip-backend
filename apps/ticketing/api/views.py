from __future__ import annotations

import io

import qrcode
import qrcode.image.svg
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import ListAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.throttling import WriteScopedRateThrottle
from apps.operators.selectors import get_operator_for_user, is_active_agent_of
from apps.trips.models import Trip

from .. import services
from ..models import Ticket
from .serializers import TicketManifestSerializer, TicketSerializer, TicketValidateSerializer


def _own_tickets(user):
    return Ticket.objects.filter(booking__customer=user).select_related(
        "booking",
        "booking__currency",
        "trip",
        "trip__route__origin",
        "trip__route__destination",
        "trip__operator",
        "trip__vehicle",
    )


class TicketListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TicketSerializer

    def get_queryset(self):
        return _own_tickets(self.request.user)


class TicketDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TicketSerializer

    def get_queryset(self):
        return _own_tickets(self.request.user)


class TicketQRView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={(200, "image/svg+xml"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        ticket = get_object_or_404(Ticket.objects.filter(booking__customer=request.user), pk=pk)
        image = qrcode.make(ticket.qr_token, image_factory=qrcode.image.svg.SvgImage)
        buffer = io.BytesIO()
        image.save(buffer)
        return HttpResponse(buffer.getvalue(), content_type="image/svg+xml")


class TicketValidateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = "ticket_validate"  # also slows brute-forcing QR tokens

    @extend_schema(request=TicketValidateSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        serializer = TicketValidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket = services.validate_ticket(
            qr_token=serializer.validated_data["qr_token"], scanned_by=request.user
        )
        return Response(
            {"result": "VALID — Passenger checked in", "ticket": TicketSerializer(ticket).data}
        )


class TripManifestView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request, trip_id):
        trip = get_object_or_404(Trip, pk=trip_id)
        operator = get_operator_for_user(request.user)
        allowed = (
            request.user.is_superuser
            or request.user.role == "ADMIN"
            or (operator and operator.id == trip.operator_id)
            or is_active_agent_of(request.user, trip.operator_id)
        )
        if not allowed:
            raise PermissionDenied(_("You cannot view this manifest."))
        tickets = Ticket.objects.filter(trip=trip).order_by("seat_number")
        return Response(
            {"trip": str(trip.id), "passengers": TicketManifestSerializer(tickets, many=True).data}
        )

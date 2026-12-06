from __future__ import annotations

from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ApplicationError
from apps.common.throttling import WriteScopedRateThrottle
from apps.trips.models import Trip

from .. import services
from ..models import Booking
from ..selectors import bookings_for_user, trip_seat_map
from .serializers import BookingCreateSerializer, BookingSerializer


class BookingListCreateView(ListAPIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = "booking"
    serializer_class = BookingSerializer

    def get_queryset(self):
        return bookings_for_user(self.request.user)

    def post(self, request):
        serializer = BookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        booking = services.create_booking(
            customer=request.user,
            trip=data["trip"],
            passengers=data["passengers"],
            contact_phone=data.get("contact_phone", ""),
            display_currency=data["display_currency"].code
            if data.get("display_currency")
            else None,
        )
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)


class BookingDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = BookingSerializer

    def get_queryset(self):
        return bookings_for_user(self.request.user)


class BookingCancelView(APIView):
    """Abandon an unpaid booking. A paid (confirmed) booking must be cancelled
    through POST /refunds/ so the cancellation policy and refund apply."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=BookingSerializer)
    def post(self, request, pk):
        booking = get_object_or_404(bookings_for_user(request.user), pk=pk)
        if booking.status == Booking.Status.CONFIRMED:
            raise ApplicationError(
                _(
                    "This booking is paid. Request a cancellation via /refunds/ so the refund policy applies."
                )
            )
        booking = services.cancel_booking(booking=booking)
        return Response(BookingSerializer(booking).data)


class TripSeatMapView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request, trip_id):
        trip = get_object_or_404(
            Trip.objects.select_related("vehicle").prefetch_related("vehicle__seats"),
            pk=trip_id,
            status=Trip.Status.PUBLISHED,
        )
        return Response({"trip": str(trip.id), "seats": trip_seat_map(trip)})

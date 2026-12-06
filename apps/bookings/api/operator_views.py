from __future__ import annotations

from django.db.models import Q
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import ListAPIView, get_object_or_404
from rest_framework.permissions import IsAuthenticated

from apps.common.permissions import IsOperator
from apps.operators.selectors import get_operator_for_user, is_active_agent_of, require_operator
from apps.trips.models import Trip

from ..models import Booking
from ..selectors import operator_bookings
from .operator_serializers import OperatorBookingSerializer


class OperatorBookingListView(ListAPIView):
    """GET /operator/bookings/?trip=&status=&q= — bookings across the operator's trips."""

    permission_classes = [IsOperator]
    serializer_class = OperatorBookingSerializer

    def get_queryset(self):
        qs = operator_bookings(require_operator(self.request.user))
        params = self.request.query_params
        if trip := params.get("trip"):
            qs = qs.filter(trip_id=trip)
        if status := params.get("status"):
            if status not in Booking.Status.values:
                raise ValidationError(
                    {"status": _("Must be one of %(values)s.") % {"values": Booking.Status.values}}
                )
            qs = qs.filter(status=status)
        if q := params.get("q", "").strip():
            qs = qs.filter(
                Q(reference__icontains=q) | Q(passengers__full_name__icontains=q)
            ).distinct()
        return qs


class TripBookingsView(ListAPIView):
    """GET /operator/trips/{id}/bookings/ — every booking on one trip (unpaginated),
    for the operator, their active agents, or an admin."""

    permission_classes = [IsAuthenticated]
    serializer_class = OperatorBookingSerializer
    pagination_class = None

    def get_queryset(self):
        trip = get_object_or_404(Trip.objects.select_related("operator"), pk=self.kwargs["trip_id"])
        user = self.request.user
        operator = get_operator_for_user(user)
        allowed = (
            user.is_superuser
            or user.role == "ADMIN"
            or (operator is not None and operator.id == trip.operator_id)
            or is_active_agent_of(user, trip.operator_id)
        )
        if not allowed:
            raise PermissionDenied(_("You cannot view this trip's bookings."))
        return operator_bookings(trip.operator).filter(trip=trip)

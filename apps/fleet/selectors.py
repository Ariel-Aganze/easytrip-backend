from __future__ import annotations

from django.db.models import QuerySet

from apps.operators.selectors import get_operator_for_user

from .models import Vehicle


def vehicles_for_user(user) -> QuerySet[Vehicle]:
    operator = get_operator_for_user(user)
    if operator is None:
        return Vehicle.objects.none()
    return (
        Vehicle.objects.filter(operator=operator)
        .select_related("vehicle_type", "operator")
        .prefetch_related("seats")
    )

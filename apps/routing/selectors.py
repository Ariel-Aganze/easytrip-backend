from __future__ import annotations

from django.db.models import QuerySet

from apps.operators.selectors import get_operator_for_user

from .models import Route


def routes_for_user(user) -> QuerySet[Route]:
    operator = get_operator_for_user(user)
    if operator is None:
        return Route.objects.none()
    return Route.objects.filter(operator=operator).select_related(
        "origin", "destination", "operator"
    )

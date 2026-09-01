from __future__ import annotations

from django.db.models import QuerySet

from .models import Operator


def get_operator_for_user(user) -> Operator | None:
    return Operator.objects.filter(user=user).select_related("country", "user").first()


def operators_by_status(status: str | None = None) -> QuerySet[Operator]:
    qs = Operator.objects.select_related("country", "user").all()
    return qs.filter(status=status) if status else qs

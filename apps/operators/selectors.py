from __future__ import annotations

from django.db.models import QuerySet
from django.utils.translation import gettext as _

from .models import AgentMembership, Operator


def get_operator_for_user(user) -> Operator | None:
    return Operator.objects.filter(user=user).select_related("country", "user").first()


def operators_by_status(status: str | None = None) -> QuerySet[Operator]:
    qs = Operator.objects.select_related("country", "user").all()
    return qs.filter(status=status) if status else qs


def agents_for_operator(operator) -> QuerySet[AgentMembership]:
    return (
        AgentMembership.objects.filter(operator=operator)
        .select_related("user")
        .order_by("-created_at")
    )


def is_active_agent_of(user, operator_id) -> bool:
    return AgentMembership.objects.filter(
        user=user, operator_id=operator_id, status=AgentMembership.Status.ACTIVE
    ).exists()


def operators_for_agent(user) -> QuerySet[Operator]:
    return Operator.objects.filter(
        agent_memberships__user=user, agent_memberships__status=AgentMembership.Status.ACTIVE
    ).distinct()


def require_operator(user) -> Operator:
    """The operator profile of the requesting user, or 404 (the web treats a
    404 as "finish setting up your operator profile")."""
    from rest_framework.exceptions import NotFound

    operator = get_operator_for_user(user)
    if operator is None:
        raise NotFound(_("You do not have an operator profile."))
    return operator

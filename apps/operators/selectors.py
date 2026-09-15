from __future__ import annotations

from django.db.models import QuerySet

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

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.common.exceptions import ApplicationError

from .models import SCOPE_FIELD, CommissionRule

DEFAULT_COMMISSION_PERCENTAGE = Decimal("10.00")  # last-resort fallback


def _quantize(amount: Decimal, decimal_places: int) -> Decimal:
    quantum = Decimal(1).scaleb(-decimal_places)  # 0.01 (2dp) or 1 (0dp)
    return amount.quantize(quantum, rounding=ROUND_HALF_UP)


# --- Resolution -------------------------------------------------------------
def resolve_commission_percentage(*, trip) -> Decimal:
    """Return the commission % for a trip, most-specific rule wins."""
    ordered_lookups = [
        Q(scope_type=CommissionRule.Scope.ROUTE, route_id=trip.route_id),
        Q(scope_type=CommissionRule.Scope.OPERATOR, operator_id=trip.operator_id),
        Q(
            scope_type=CommissionRule.Scope.VEHICLE_TYPE,
            vehicle_type_id=trip.vehicle.vehicle_type_id,
        ),
        Q(scope_type=CommissionRule.Scope.COUNTRY, country_id=trip.operator.country_id),
        Q(scope_type=CommissionRule.Scope.GLOBAL),
    ]
    for lookup in ordered_lookups:
        rule = CommissionRule.objects.filter(lookup, is_active=True).first()
        if rule is not None:
            return rule.percentage
    return DEFAULT_COMMISSION_PERCENTAGE


def quote_trip(*, trip, quantity: int = 1) -> dict:
    """Split a trip fare (× quantity) into commission and operator amount."""
    percentage = resolve_commission_percentage(trip=trip)
    decimal_places = trip.currency.decimal_places
    ticket_total = trip.price * quantity
    commission = _quantize(ticket_total * percentage / Decimal(100), decimal_places)
    operator_amount = ticket_total - commission  # subtraction => halves always sum to total
    return {
        "currency": trip.currency.code,
        "unit_price": trip.price,
        "quantity": quantity,
        "ticket_total": ticket_total,
        "commission_percentage": percentage,
        "commission_amount": commission,
        "operator_amount": operator_amount,
    }


# --- Admin management -------------------------------------------------------
def _target_filter(*, scope_type, country, vehicle_type, operator, route) -> Q:
    if scope_type == CommissionRule.Scope.GLOBAL:
        return Q(scope_type=CommissionRule.Scope.GLOBAL)
    field = SCOPE_FIELD[scope_type]
    value = {
        "country": country,
        "vehicle_type": vehicle_type,
        "operator": operator,
        "route": route,
    }[field]
    return Q(scope_type=scope_type, **{field: value})


def _validate_scope(*, scope_type, country, vehicle_type, operator, route) -> None:
    targets = {
        "country": country,
        "vehicle_type": vehicle_type,
        "operator": operator,
        "route": route,
    }
    if scope_type == CommissionRule.Scope.GLOBAL:
        if any(targets.values()):
            raise ApplicationError(_("A global rule must not set any target."))
        return
    field = SCOPE_FIELD[scope_type]
    if targets[field] is None:
        raise ApplicationError(
            _("A %(scope_type)s rule requires a %(field)s.")
            % {"scope_type": scope_type, "field": field}
        )
    for name, value in targets.items():
        if name != field and value is not None:
            raise ApplicationError(
                _("A %(scope_type)s rule must only set %(field)s.")
                % {"scope_type": scope_type, "field": field}
            )


def _ensure_no_active_duplicate(
    *, scope_type, country, vehicle_type, operator, route, exclude_pk=None
) -> None:
    qs = CommissionRule.objects.filter(
        _target_filter(
            scope_type=scope_type,
            country=country,
            vehicle_type=vehicle_type,
            operator=operator,
            route=route,
        ),
        is_active=True,
    )
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    if qs.exists():
        raise ApplicationError(_("An active commission rule already exists for this scope."))


@transaction.atomic
def create_commission_rule(
    *,
    scope_type,
    percentage,
    country=None,
    vehicle_type=None,
    operator=None,
    route=None,
    description="",
    is_active=True,
) -> CommissionRule:
    _validate_scope(
        scope_type=scope_type,
        country=country,
        vehicle_type=vehicle_type,
        operator=operator,
        route=route,
    )
    if not (0 <= percentage <= 100):
        raise ApplicationError(_("Percentage must be between 0 and 100."))
    if is_active:
        _ensure_no_active_duplicate(
            scope_type=scope_type,
            country=country,
            vehicle_type=vehicle_type,
            operator=operator,
            route=route,
        )
    return CommissionRule.objects.create(
        scope_type=scope_type,
        percentage=percentage,
        country=country,
        vehicle_type=vehicle_type,
        operator=operator,
        route=route,
        description=description,
        is_active=is_active,
    )


@transaction.atomic
def update_commission_rule(*, rule: CommissionRule, **fields) -> CommissionRule:
    scope_type = fields.get("scope_type", rule.scope_type)
    country = fields.get("country", rule.country)
    vehicle_type = fields.get("vehicle_type", rule.vehicle_type)
    operator = fields.get("operator", rule.operator)
    route = fields.get("route", rule.route)
    percentage = fields.get("percentage", rule.percentage)
    is_active = fields.get("is_active", rule.is_active)

    _validate_scope(
        scope_type=scope_type,
        country=country,
        vehicle_type=vehicle_type,
        operator=operator,
        route=route,
    )
    if not (0 <= percentage <= 100):
        raise ApplicationError(_("Percentage must be between 0 and 100."))
    if is_active:
        _ensure_no_active_duplicate(
            scope_type=scope_type,
            country=country,
            vehicle_type=vehicle_type,
            operator=operator,
            route=route,
            exclude_pk=rule.pk,
        )
    for key, value in fields.items():
        setattr(rule, key, value)
    rule.save()
    return rule

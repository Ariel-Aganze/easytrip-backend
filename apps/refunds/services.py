from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.audit.services import audit
from apps.bookings.models import Booking
from apps.bookings.services import cancel_booking
from apps.common.exceptions import ApplicationError
from apps.payments.models import Payment
from apps.payments.providers import get_provider

from .models import CancellationPolicy, Refund


def _ref() -> str:
    return f"RF-{uuid4().hex[:12].upper()}"


def _quantize(amount: Decimal, decimal_places: int) -> Decimal:
    return amount.quantize(Decimal(1).scaleb(-decimal_places), rounding=ROUND_HALF_UP)


def resolve_policy(operator) -> CancellationPolicy | None:
    policy = (
        CancellationPolicy.objects.filter(operator=operator, is_active=True)
        .prefetch_related("tiers")
        .first()
    )
    if policy:
        return policy
    return (
        CancellationPolicy.objects.filter(operator__isnull=True, is_active=True)
        .prefetch_related("tiers")
        .first()
    )


def _tier_percentage(policy: CancellationPolicy | None, hours_before: float) -> Decimal:
    if policy is None:
        return Decimal("0.00")
    for tier in policy.tiers.all():  # ordered by -min_hours_before
        if hours_before >= tier.min_hours_before:
            return tier.refund_percentage
    return Decimal("0.00")


def _hours_before(booking: Booking) -> float:
    return (booking.trip.departure_datetime - timezone.now()).total_seconds() / 3600


def _amounts(booking: Booking, percentage: Decimal) -> dict:
    dp = booking.currency.decimal_places
    refund_amount = _quantize(booking.ticket_total * percentage / Decimal(100), dp)
    operator_clawback = _quantize(booking.operator_amount * percentage / Decimal(100), dp)
    platform_adjustment = refund_amount - operator_clawback  # commission's share, by subtraction
    return {
        "refund_percentage": percentage,
        "refund_amount": refund_amount,
        "operator_clawback": operator_clawback,
        "platform_adjustment": platform_adjustment,
        "currency": booking.currency.code,
    }


def compute_refund(*, booking: Booking) -> dict:
    """Preview: what the customer would get if they cancelled now."""
    hours = _hours_before(booking)
    percentage = _tier_percentage(resolve_policy(booking.trip.operator), hours)
    quote = _amounts(booking, percentage)
    quote["hours_before"] = round(hours, 2)
    return quote


@transaction.atomic
def _create_refund(booking: Booking, reason: str, percentage: Decimal) -> Refund:
    from apps.payments.services import record_refund_against_payout

    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status != Booking.Status.CONFIRMED:
        raise ApplicationError(_("Only a confirmed booking can be refunded."))
    if Refund.objects.filter(booking=booking, kind=Refund.Kind.CANCELLATION).exists():
        raise ApplicationError(_("A refund already exists for this booking."))
    amounts = _amounts(booking, percentage)
    refund = Refund.objects.create(
        booking=booking,
        kind=Refund.Kind.CANCELLATION,
        payment=_successful_payment(booking),
        reference=_ref(),
        reason=reason,
        refund_percentage=amounts["refund_percentage"],
        refund_amount=amounts["refund_amount"],
        operator_clawback=amounts["operator_clawback"],
        platform_adjustment=amounts["platform_adjustment"],
        currency=booking.currency,
        status=Refund.Status.PENDING,
    )
    cancel_booking(booking=booking)  # frees seats, voids tickets (via signals)
    record_refund_against_payout(refund=refund)  # clawback if the operator was paid
    audit(
        action="refund.create",
        target=refund,
        booking=booking.reference,
        kind=refund.kind,
        percentage=refund.refund_percentage,
        amount=refund.refund_amount,
        operator_clawback=refund.operator_clawback,
        currency=refund.currency_id,
        reason=reason,
    )
    return refund


def _successful_payment(booking: Booking) -> Payment | None:
    return (
        booking.payments.filter(status=Payment.Status.SUCCESS)
        .exclude(refunds__kind=Refund.Kind.UNFULFILLED_PAYMENT)
        .order_by("-created_at")
        .first()
    )


@transaction.atomic
def refund_unfulfilled_payment(*, payment: Payment, reason: str) -> Refund:
    """The customer was charged but got no seat. Return the full amount; the
    operator was never owed anything for it, so there is no clawback."""
    existing = Refund.objects.filter(payment=payment).first()
    if existing is not None:
        return existing  # idempotent (webhook retries)
    refund = Refund.objects.create(
        booking=payment.booking,
        kind=Refund.Kind.UNFULFILLED_PAYMENT,
        payment=payment,
        reference=_ref(),
        reason=reason[:255],
        refund_percentage=Decimal("100.00"),
        refund_amount=payment.amount,
        operator_clawback=Decimal("0.00"),
        platform_adjustment=payment.amount,
        currency=payment.currency,
        status=Refund.Status.PENDING,
    )
    audit(
        action="refund.create",
        target=refund,
        booking=payment.booking.reference,
        payment=payment.reference,
        kind=refund.kind,
        amount=refund.refund_amount,
        currency=refund.currency_id,
        reason=reason,
    )
    return _disburse(refund)


def _disburse(refund: Refund) -> Refund:
    if refund.refund_amount <= 0:  # no-show / too late: nothing to send
        refund.status = Refund.Status.SUCCESS
        refund.processed_at = timezone.now()
        refund.save(update_fields=["status", "processed_at", "updated_at"])
        return refund

    payment = refund.payment or _successful_payment(refund.booking)
    if payment is None:
        refund.status = Refund.Status.FAILED
        refund.failure_reason = "No successful payment to refund against."
        refund.save(update_fields=["status", "failure_reason", "updated_at"])
        return refund

    try:
        result = get_provider().payout(
            amount=refund.refund_amount,
            currency=refund.currency.code,
            msisdn=payment.msisdn,
            network=payment.network,
            reference=refund.reference,
        )
    except Exception as exc:
        refund.status = Refund.Status.FAILED
        refund.failure_reason = str(exc)[:255]
        refund.save(update_fields=["status", "failure_reason", "updated_at"])
        return refund

    refund.provider_reference = result.provider_reference
    refund.raw = result.raw
    refund.status = {"SUCCESS": Refund.Status.SUCCESS, "PENDING": Refund.Status.PROCESSING}.get(
        result.status, Refund.Status.FAILED
    )
    if refund.status == Refund.Status.SUCCESS:
        refund.processed_at = timezone.now()
    refund.save()
    return refund


def request_refund(*, booking: Booking, reason: str = "") -> Refund:
    """Customer-initiated cancellation: refund per the applicable policy."""
    percentage = _tier_percentage(resolve_policy(booking.trip.operator), _hours_before(booking))
    refund = _create_refund(booking, reason or "Customer cancellation", percentage)
    return _disburse(refund)


def refund_full(*, booking: Booking, reason: str = "Trip cancelled") -> Refund:
    """Full refund regardless of timing (e.g. the operator cancelled the trip)."""
    refund = _create_refund(booking, reason, Decimal("100.00"))
    return _disburse(refund)


def retry_refund(*, refund: Refund) -> Refund:
    if refund.status != Refund.Status.FAILED:
        raise ApplicationError(_("Only a failed refund can be retried."))
    return _disburse(refund)


def retry_failed_refunds() -> int:
    count = 0
    for refund in Refund.objects.filter(status=Refund.Status.FAILED):
        _disburse(refund)
        count += 1
    return count

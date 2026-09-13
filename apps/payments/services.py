from __future__ import annotations

from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import confirm_booking
from apps.common.exceptions import ApplicationError

from .models import Payment, Payout, WebhookEvent
from .providers import WebhookEventData, get_provider

_PAYMENT_STATUS = {
    "PENDING": Payment.Status.PENDING,
    "SUCCESS": Payment.Status.SUCCESS,
    "FAILED": Payment.Status.FAILED,
}
_PAYOUT_STATUS = {
    "PENDING": Payout.Status.PROCESSING,
    "SUCCESS": Payout.Status.SUCCESS,
    "FAILED": Payout.Status.FAILED,
}


def _reference(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12].upper()}"


# --- Customer payment -------------------------------------------------------
def initiate_payment(*, booking: Booking, network: str, msisdn: str) -> Payment:
    if booking.status != Booking.Status.PENDING:
        raise ApplicationError("This booking is not awaiting payment.")
    if booking.hold_expires_at and booking.hold_expires_at <= timezone.now():
        raise ApplicationError("The seat hold has expired. Please book again.")
    if booking.payments.filter(status=Payment.Status.SUCCESS).exists():
        raise ApplicationError("This booking is already paid.")

    payment = Payment.objects.create(
        booking=booking,
        reference=_reference("PAY"),
        provider=settings.PAYMENT_PROVIDER,
        network=network,
        msisdn=msisdn,
        amount=booking.ticket_total,
        currency=booking.currency,
        status=Payment.Status.INITIATED,
    )
    try:
        result = get_provider().collect(
            amount=payment.amount,
            currency=payment.currency.code,
            msisdn=msisdn,
            network=network,
            reference=payment.reference,
        )
    except Exception as exc:  # provider/network error
        payment.status = Payment.Status.FAILED
        payment.failure_reason = str(exc)[:255]
        payment.save(update_fields=["status", "failure_reason", "updated_at"])
        # Fixed: Appended 'from None' to satisfy exception chaining rules 👇
        raise ApplicationError("Could not initiate the payment. Please try again.") from None

    payment.provider_reference = result.provider_reference
    payment.raw = result.raw
    payment.status = _PAYMENT_STATUS.get(result.status, Payment.Status.PENDING)
    payment.save(update_fields=["provider_reference", "raw", "status", "updated_at"])

    if payment.status == Payment.Status.SUCCESS:  # synchronous providers
        _settle_successful_payment(payment)
    return payment


def _settle_successful_payment(payment: Payment) -> None:
    """Mark paid, confirm the booking (persist seats), then pay out the operator.
    Idempotent: safe to run again from a retried webhook."""
    booking = payment.booking
    with transaction.atomic():
        payment.status = Payment.Status.SUCCESS
        payment.processed_at = payment.processed_at or timezone.now()
        payment.failure_reason = ""
        payment.save(update_fields=["status", "processed_at", "failure_reason", "updated_at"])
        if booking.status == Booking.Status.PENDING:
            try:
                confirm_booking(booking=booking)
            except ApplicationError as exc:
                # Paid, but the seat was lost -> flag for refund (refunds step).
                payment.failure_reason = f"seat_conflict:{exc}"[:255]
                payment.save(update_fields=["failure_reason", "updated_at"])
                return

    booking.refresh_from_db()
    if booking.status == Booking.Status.CONFIRMED:
        from apps.common.tasks import enqueue

        from .tasks import initiate_payout_task

        enqueue(initiate_payout_task, str(booking.id))


# --- Operator payout --------------------------------------------------------
def initiate_payout(*, booking: Booking) -> Payout:
    operator = booking.trip.operator
    account = (
        operator.payout_accounts.filter(is_default=True).first() or operator.payout_accounts.first()
    )

    payout, _ = Payout.objects.get_or_create(
        booking=booking,
        defaults={
            "reference": _reference("PO"),
            "operator": operator,
            "payout_account": account,
            "amount": booking.operator_amount,
            "currency": booking.currency,
            "provider": settings.PAYMENT_PROVIDER,
            "status": Payout.Status.PENDING,
        },
    )
    if payout.status == Payout.Status.SUCCESS:
        return payout
    if account is None:
        payout.status = Payout.Status.FAILED
        payout.failure_reason = "No payout account configured for this operator."
        payout.save(update_fields=["status", "failure_reason", "updated_at"])
        return payout

    payout.payout_account = account
    payout.status = Payout.Status.PROCESSING
    payout.attempts += 1
    payout.save(update_fields=["payout_account", "status", "attempts", "updated_at"])

    try:
        result = get_provider().payout(
            amount=payout.amount,
            currency=payout.currency.code,
            msisdn=account.msisdn,
            network=account.provider,
            reference=payout.reference,
        )
    except Exception as exc:
        payout.status = Payout.Status.FAILED
        payout.failure_reason = str(exc)[:255]
        payout.save(update_fields=["status", "failure_reason", "updated_at"])
        return payout

    payout.provider_reference = result.provider_reference
    payout.raw = result.raw
    payout.status = _PAYOUT_STATUS.get(result.status, Payout.Status.PROCESSING)
    if payout.status == Payout.Status.SUCCESS:
        payout.processed_at = timezone.now()
    payout.save()
    return payout


def retry_failed_payouts() -> int:
    """Reconciliation: re-attempt every failed payout."""
    failed = Payout.objects.filter(status=Payout.Status.FAILED).select_related("booking")
    count = 0
    for payout in failed:
        initiate_payout(booking=payout.booking)
        count += 1
    return count


# --- Webhooks ---------------------------------------------------------------
def process_webhook(*, provider_name: str, data: WebhookEventData) -> dict:
    event, created = WebhookEvent.objects.get_or_create(
        provider=provider_name,
        event_id=data.event_id,
        defaults={"kind": data.kind, "payload": data.raw},
    )
    if not created:
        return {"status": "duplicate"}  # already processed -> idempotent no-op

    if data.kind == "payment":
        payment = Payment.objects.filter(reference=data.reference).first()
        if payment and payment.status != Payment.Status.SUCCESS:
            if data.status == "SUCCESS":
                _settle_successful_payment(payment)
            elif data.status == "FAILED":
                payment.status = Payment.Status.FAILED
                payment.failure_reason = "Provider reported failure."
                payment.save(update_fields=["status", "failure_reason", "updated_at"])
    elif data.kind == "payout":
        payout = Payout.objects.filter(reference=data.reference).first()
        if payout:
            payout.status = _PAYOUT_STATUS.get(data.status, payout.status)
            if data.status == "SUCCESS":
                payout.processed_at = timezone.now()
            payout.save(update_fields=["status", "processed_at", "updated_at"])

    event.processed = True
    event.save(update_fields=["processed", "updated_at"])
    return {"status": "processed"}

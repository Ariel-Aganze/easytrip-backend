from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.core.mail import mail_admins
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.bookings.models import Booking
from apps.bookings.services import confirm_booking, revive_expired_booking
from apps.common.exceptions import ApplicationError
from apps.operators.models import Operator

from .models import OperatorLedgerEntry, Payment, Payout, WebhookEvent
from .providers import WebhookEventData, get_provider

logger = logging.getLogger(__name__)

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
ZERO = Decimal("0.00")


def _reference(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12].upper()}"


# --- Customer payment -------------------------------------------------------
def payment_options(trip) -> list[dict]:
    """Mobile Money networks a customer can pay with for this trip: those of
    the origin and destination countries (cross-border travellers pay from
    either side). SRS §12, §31."""
    countries = []
    for country in (trip.route.origin.country, trip.route.destination.country):
        if country not in countries:
            countries.append(country)
    return [
        {
            "country": c.code,
            "calling_code": c.calling_code,
            "networks": list(c.payment_networks),
        }
        for c in countries
    ]


def _validate_network(booking: Booking, network: str, msisdn: str) -> None:
    options = [o for o in payment_options(booking.trip) if o["networks"]]
    if not options:
        return  # no per-country config yet: accept any network
    for option in options:
        if network in option["networks"] and msisdn.startswith(option["calling_code"]):
            return
    offered = ", ".join(f"{n} ({o['calling_code']})" for o in options for n in o["networks"])
    raise ApplicationError(
        _("%(network)s with number %(msisdn)s can't be used for this trip. Options: %(offered)s.")
        % {"network": network, "msisdn": msisdn, "offered": offered}
    )


def initiate_payment(*, booking: Booking, network: str, msisdn: str) -> Payment:
    _validate_network(booking, network, msisdn)
    if booking.status != Booking.Status.PENDING:
        raise ApplicationError(_("This booking is not awaiting payment."))
    if booking.hold_expires_at and booking.hold_expires_at <= timezone.now():
        raise ApplicationError(_("The seat hold has expired. Please book again."))
    if booking.payments.filter(status=Payment.Status.SUCCESS).exists():
        raise ApplicationError(_("This booking is already paid."))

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
        raise ApplicationError(_("Could not initiate the payment. Please try again.")) from None

    payment.provider_reference = result.provider_reference
    payment.raw = result.raw
    payment.status = _PAYMENT_STATUS.get(result.status, Payment.Status.PENDING)
    payment.save(update_fields=["provider_reference", "raw", "status", "updated_at"])

    if payment.status == Payment.Status.SUCCESS:  # synchronous providers
        _settle_successful_payment(payment)
    return payment


def _settle_successful_payment(payment: Payment) -> None:
    """Mark the payment paid and give the customer what they paid for.

    Idempotent: safe to run again from a retried webhook. Whatever state the
    booking is in when the money lands, the customer either gets their seat or
    gets their money back - money is never silently kept:

    * PENDING   -> confirm; if the seat was lost meanwhile, refund in full.
    * EXPIRED   -> revive and confirm if the seats are still free, else refund.
    * CANCELLED -> refund in full (e.g. the trip was cancelled mid-payment).
    * CONFIRMED by a *different* payment -> duplicate charge, refund in full.
    """
    from apps.refunds.services import refund_unfulfilled_payment

    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        payment.status = Payment.Status.SUCCESS
        payment.processed_at = payment.processed_at or timezone.now()
        payment.failure_reason = ""
        payment.save(update_fields=["status", "processed_at", "failure_reason", "updated_at"])

        booking = Booking.objects.select_for_update().get(pk=payment.booking_id)
        other_success = (
            booking.payments.filter(status=Payment.Status.SUCCESS).exclude(pk=payment.pk).exists()
        )
        unfulfilled_reason = None

        if other_success:
            unfulfilled_reason = "Duplicate payment: the booking was already paid."
        elif booking.status == Booking.Status.CONFIRMED:
            pass  # already settled by this payment (webhook retry)
        elif booking.status in (Booking.Status.PENDING, Booking.Status.EXPIRED):
            try:
                with transaction.atomic():  # savepoint: keep the payment row on failure
                    if booking.status == Booking.Status.EXPIRED:
                        revive_expired_booking(booking=booking)
                    confirm_booking(booking=booking)
            except ApplicationError as exc:
                unfulfilled_reason = f"Seat no longer available: {exc}"
        else:  # CANCELLED
            unfulfilled_reason = "The booking was cancelled before the payment completed."

        if unfulfilled_reason:
            payment.failure_reason = unfulfilled_reason[:255]
            payment.save(update_fields=["failure_reason", "updated_at"])
            refund = refund_unfulfilled_payment(payment=payment, reason=unfulfilled_reason)
            _alert_admins(
                f"Auto-refund {refund.reference} for payment {payment.reference}",
                f"Booking {booking.reference}: {unfulfilled_reason}\n"
                f"Refund {refund.reference}: {refund.refund_amount} {refund.currency_id} "
                f"[{refund.status}] {refund.failure_reason}",
            )
            return

        booking.refresh_from_db()
        if booking.status == Booking.Status.CONFIRMED:
            payout = schedule_payout(booking=booking)
            if payout.release_after is None:
                _enqueue_payout(booking)


def _enqueue_payout(booking: Booking) -> None:
    """Send the payout in the background. The Payout row already exists, so if
    the broker is down the reconciliation job still picks it up later."""
    from apps.common.tasks import enqueue

    from .tasks import initiate_payout_task

    enqueue(initiate_payout_task, str(booking.id))


def _alert_admins(subject: str, message: str) -> None:
    logger.error("%s - %s", subject, message)
    try:
        mail_admins(subject, message, fail_silently=True)
    except Exception:  # never let alerting break money flows
        logger.exception("mail_admins failed")


# --- Operator payout --------------------------------------------------------
def _release_after(booking: Booking):
    if settings.PAYOUT_RELEASE_MODE == "AFTER_DEPARTURE":
        return booking.trip.departure_datetime + timedelta(
            hours=settings.PAYOUT_RELEASE_DELAY_HOURS
        )
    return None


def operator_entitlement(booking: Booking) -> Decimal:
    """What the operator is owed for this booking right now: their share,
    minus whatever a cancellation refund took back from it."""
    if booking.status not in (Booking.Status.CONFIRMED, Booking.Status.CANCELLED):
        return ZERO
    if not booking.payments.filter(status=Payment.Status.SUCCESS).exists():
        return ZERO
    cancellations = booking.refunds.filter(kind="CANCELLATION")
    if booking.status == Booking.Status.CANCELLED and not cancellations.exists():
        return ZERO  # cancelled without a policy refund - nothing earned
    clawback = cancellations.aggregate(s=Sum("operator_clawback"))["s"] or ZERO
    return max(booking.operator_amount - clawback, ZERO)


def outstanding_debt(*, operator: Operator, currency_id: str, exclude_payout=None) -> Decimal:
    """Clawbacks not yet recovered from later payouts (positive number)."""
    entries = OperatorLedgerEntry.objects.filter(operator=operator, currency_id=currency_id)
    if exclude_payout is not None:
        entries = entries.exclude(Q(kind=OperatorLedgerEntry.Kind.RECOVERY, payout=exclude_payout))
    balance = entries.aggregate(s=Sum("amount"))["s"] or ZERO
    return max(-balance, ZERO)


def schedule_payout(*, booking: Booking) -> Payout:
    """Create the booking's payout record (idempotent). Sending happens in
    initiate_payout, immediately or after release_after."""
    operator = booking.trip.operator
    payout, _ = Payout.objects.get_or_create(
        booking=booking,
        defaults={
            "reference": _reference("PO"),
            "operator": operator,
            "gross_amount": booking.operator_amount,
            "amount": booking.operator_amount,
            "currency": booking.currency,
            "provider": settings.PAYMENT_PROVIDER,
            "status": Payout.Status.PENDING,
            "release_after": _release_after(booking),
        },
    )
    return payout


def initiate_payout(*, booking: Booking) -> Payout:
    """Send (or re-send) the operator's payout for a booking.

    The amount is computed at send time: the operator's current entitlement
    (after any refund), minus outstanding clawback debt from earlier refunds.
    """
    payout = schedule_payout(booking=booking)

    with transaction.atomic():
        # Lock the operator so two payouts can't recover the same debt twice.
        Operator.objects.select_for_update().get(pk=payout.operator_id)
        payout = Payout.objects.select_for_update().get(pk=payout.pk)
        booking = Booking.objects.get(pk=booking.pk)

        if payout.status in (
            Payout.Status.SUCCESS,
            Payout.Status.PROCESSING,
            Payout.Status.CANCELLED,
        ):
            return payout
        if payout.release_after and payout.release_after > timezone.now():
            return payout  # not due yet

        # This payout never reached the operator (PENDING/FAILED), and below we
        # pay the *net* entitlement. Any clawback recorded for this booking
        # (refund while the payout was in flight, which then failed) is
        # therefore already absorbed - drop it so it isn't charged twice.
        OperatorLedgerEntry.objects.filter(
            booking=booking, kind=OperatorLedgerEntry.Kind.CLAWBACK
        ).delete()

        entitlement = operator_entitlement(booking)
        recovery_qs = OperatorLedgerEntry.objects.filter(
            payout=payout, kind=OperatorLedgerEntry.Kind.RECOVERY
        )
        if entitlement <= 0:
            recovery_qs.delete()  # debt not recovered after all
            payout.status = Payout.Status.CANCELLED
            payout.gross_amount = payout.deducted_amount = payout.amount = ZERO
            payout.failure_reason = "Nothing owed: the booking was fully refunded."
            payout.save()
            return payout

        debt = outstanding_debt(
            operator=payout.operator, currency_id=payout.currency_id, exclude_payout=payout
        )
        deduction = min(debt, entitlement)
        recovery_qs.delete()
        if deduction > 0:
            OperatorLedgerEntry.objects.create(
                operator=payout.operator,
                currency_id=payout.currency_id,
                kind=OperatorLedgerEntry.Kind.RECOVERY,
                amount=deduction,
                booking=booking,
                payout=payout,
                note=f"Withheld from payout {payout.reference}",
            )

        payout.gross_amount = entitlement
        payout.deducted_amount = deduction
        payout.amount = entitlement - deduction
        payout.failure_reason = ""

        if payout.amount <= 0:  # fully offset against debt - nothing to send
            payout.status = Payout.Status.SUCCESS
            payout.processed_at = timezone.now()
            payout.failure_reason = "Fully offset against outstanding balance."
            payout.save()
            return payout

        account = (
            payout.operator.payout_accounts.filter(is_default=True).first()
            or payout.operator.payout_accounts.first()
        )
        if account is None:
            payout.status = Payout.Status.FAILED
            payout.failure_reason = "No payout account configured for this operator."
            payout.save()
            return payout

        payout.payout_account = account
        payout.status = Payout.Status.PROCESSING
        payout.attempts += 1
        payout.save()

    # Provider call outside the transaction: PROCESSING is committed first, so
    # a concurrent refund sees the money as "sent" and records a clawback.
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
    elif payout.status == Payout.Status.FAILED:
        payout.failure_reason = "Provider rejected the payout."
    payout.save()
    return payout


def record_refund_against_payout(*, refund) -> None:
    """Called when a cancellation refund is created.

    If the operator's share already left (payout SUCCESS/PROCESSING), record
    the clawback as debt to recover from future payouts. Otherwise nothing to
    do: the unsent payout will pay the reduced entitlement when it goes out.
    """
    if refund.operator_clawback <= 0:
        return
    payout = Payout.objects.select_for_update().filter(booking_id=refund.booking_id).first()
    if payout is None or payout.status not in (Payout.Status.SUCCESS, Payout.Status.PROCESSING):
        return
    OperatorLedgerEntry.objects.get_or_create(
        refund=refund,
        kind=OperatorLedgerEntry.Kind.CLAWBACK,
        defaults={
            "operator_id": payout.operator_id,
            "currency_id": refund.currency_id,
            "amount": -refund.operator_clawback,
            "booking_id": refund.booking_id,
            "note": f"Refund {refund.reference} after payout {payout.reference}",
        },
    )


def reconcile_payouts() -> dict:
    """Periodic safety net for operator payouts:

    1. confirmed, paid bookings that have no payout record (lost task);
    2. payouts that are due (release_after passed) or stuck PENDING;
    3. FAILED payouts, up to PAYOUT_MAX_ATTEMPTS.
    """
    now = timezone.now()
    missing = list(
        Booking.objects.filter(
            status=Booking.Status.CONFIRMED,
            payout__isnull=True,
            payments__status=Payment.Status.SUCCESS,
        ).distinct()
    )
    for booking in missing:
        schedule_payout(booking=booking)
    missing_ids = [b.id for b in missing]

    stale_cutoff = now - timedelta(minutes=settings.PAYOUT_STALE_MINUTES)
    due = Payout.objects.filter(
        Q(status=Payout.Status.PENDING)
        & (
            Q(release_after__lte=now)
            | Q(release_after__isnull=True, updated_at__lte=stale_cutoff)
            | Q(release_after__isnull=True, booking_id__in=missing_ids)
        )
        | Q(status=Payout.Status.FAILED, attempts__lt=settings.PAYOUT_MAX_ATTEMPTS)
    ).select_related("booking")

    sent = 0
    for payout in due:
        initiate_payout(booking=payout.booking)
        sent += 1
    return {"created": len(missing_ids), "attempted": sent}


def retry_failed_payouts() -> int:
    """Backwards-compatible entry point (management command / old beat entry)."""
    return reconcile_payouts()["attempted"]


# --- Webhooks ---------------------------------------------------------------
def process_webhook(*, provider_name: str, data: WebhookEventData) -> dict:
    event, created = WebhookEvent.objects.get_or_create(
        provider=provider_name,
        event_id=data.event_id,
        defaults={"kind": data.kind, "payload": data.raw},
    )
    if not created and event.processed:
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
        if payout and payout.status not in (Payout.Status.SUCCESS, Payout.Status.CANCELLED):
            payout.status = _PAYOUT_STATUS.get(data.status, payout.status)
            if data.status == "SUCCESS":
                payout.processed_at = timezone.now()
            elif data.status == "FAILED":
                payout.failure_reason = "Provider reported payout failure."
            payout.save(update_fields=["status", "processed_at", "failure_reason", "updated_at"])

    event.processed = True
    event.save(update_fields=["processed", "updated_at"])
    return {"status": "processed"}


def reconcile_pending_payments() -> dict:
    """Periodic: payments with no webhook after PAYMENT_STALE_MINUTES are
    looked up at the provider. SUCCESS / FAILED are applied exactly as a
    webhook would be (seat confirmed or customer refunded). Payments still
    unknown after PAYMENT_TIMEOUT_HOURS are marked FAILED so they stop being
    polled; if the money arrives later, the webhook still settles or refunds it."""
    now = timezone.now()
    stale = Payment.objects.filter(
        status__in=[Payment.Status.INITIATED, Payment.Status.PENDING],
        created_at__lte=now - timedelta(minutes=settings.PAYMENT_STALE_MINUTES),
    )
    provider = get_provider()
    counts = {"checked": 0, "succeeded": 0, "failed": 0, "timed_out": 0}
    for payment in stale:
        counts["checked"] += 1
        try:
            result = provider.query_status(reference=payment.reference, kind="payment")
        except Exception:
            logger.exception("Status query failed for %s", payment.reference)
            continue
        if result.status == "SUCCESS":
            _settle_successful_payment(payment)
            counts["succeeded"] += 1
        elif result.status == "FAILED":
            Payment.objects.filter(pk=payment.pk).update(
                status=Payment.Status.FAILED,
                failure_reason="Provider reported failure (status query).",
            )
            counts["failed"] += 1
        elif payment.created_at <= now - timedelta(hours=settings.PAYMENT_TIMEOUT_HOURS):
            Payment.objects.filter(pk=payment.pk).update(
                status=Payment.Status.FAILED,
                failure_reason="No confirmation from the provider (timed out).",
            )
            counts["timed_out"] += 1
    return counts

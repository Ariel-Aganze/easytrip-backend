"""Dev-only: complete a pending mock payment as if the provider's webhook arrived.

    python manage.py simulate_payment BK-001234            # by booking reference
    python manage.py simulate_payment PAY-1A2B3C4D5E6F     # by payment reference
    python manage.py simulate_payment BK-001234 --status FAILED

It goes through the same `process_webhook` service a real signed webhook uses
(dedupe ledger, settlement, booking confirmation, ticket issue, payout), so the
mobile app's payment-status screen sees exactly what it would in production.
"""

from __future__ import annotations

from uuid import uuid4

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.payments.models import Payment
from apps.payments.providers import WebhookEventData
from apps.payments.services import process_webhook


class Command(BaseCommand):
    help = "Simulate the provider webhook for a pending payment (mock provider only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "reference", help="Booking reference (BK-…) or payment reference (PAY-…)."
        )
        parser.add_argument(
            "--status",
            choices=["SUCCESS", "FAILED"],
            default="SUCCESS",
            help="Outcome to simulate.",
        )

    def handle(self, *args, reference: str, status: str, **options):
        if settings.PAYMENT_PROVIDER != "mock":
            raise CommandError(
                f"Refusing to simulate payments with PAYMENT_PROVIDER={settings.PAYMENT_PROVIDER!r}; "
                "this command is for the mock provider only."
            )

        payment = self._find_payment(reference.strip().upper())
        if payment.status == Payment.Status.SUCCESS:
            raise CommandError(f"Payment {payment.reference} is already SUCCESS.")

        result = process_webhook(
            provider_name="mock",
            data=WebhookEventData(
                event_id=f"sim-{uuid4().hex}",
                kind="payment",
                reference=payment.reference,
                status=status,
                raw={"simulated": True, "via": "simulate_payment"},
            ),
        )

        payment.refresh_from_db()
        booking = payment.booking
        booking.refresh_from_db()
        self.stdout.write(
            self.style.SUCCESS(
                f"Webhook {result['status']}: payment {payment.reference} → {payment.status}, "
                f"booking {booking.reference} → {booking.status}"
            )
        )
        if payment.failure_reason:
            self.stdout.write(self.style.WARNING(f"Note: {payment.failure_reason}"))

    @staticmethod
    def _find_payment(reference: str) -> Payment:
        if reference.startswith("BK-"):
            payment = (
                Payment.objects.filter(booking__reference=reference)
                .exclude(status=Payment.Status.FAILED)
                .order_by("-created_at")
                .first()
            )
            if payment is None:
                raise CommandError(
                    f"No payment found for booking {reference}. Initiate the payment in the app first."
                )
            return payment
        payment = Payment.objects.filter(reference=reference).first()
        if payment is None:
            raise CommandError(f"No payment with reference {reference}.")
        return payment

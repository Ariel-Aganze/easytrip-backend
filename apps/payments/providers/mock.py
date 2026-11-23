from __future__ import annotations

import hashlib
import hmac

from django.conf import settings

from .base import PaymentProvider, ProviderResult, WebhookEventData


class MockProvider(PaymentProvider):
    """Fully working local/dev/test provider. Collections are async (PENDING);
    completion arrives via a (simulated) signed webhook. Payouts settle at once."""

    name = "mock"

    def collect(
        self, *, amount, currency, msisdn, network, reference, metadata=None
    ) -> ProviderResult:
        return ProviderResult(
            provider_reference=f"MOCK-C-{reference}", status="PENDING", raw={"simulated": True}
        )

    def payout(
        self, *, amount, currency, msisdn, network, reference, metadata=None
    ) -> ProviderResult:
        return ProviderResult(
            provider_reference=f"MOCK-P-{reference}", status="SUCCESS", raw={"simulated": True}
        )

    # Dev/test hook: references listed here report this status when queried.
    simulated_status: dict[str, str] = {}

    def query_status(self, *, reference: str, kind: str = "payment") -> ProviderResult:
        status = self.simulated_status.get(reference, "PENDING")
        return ProviderResult(
            provider_reference=f"MOCK-Q-{reference}", status=status, raw={"simulated": True}
        )

    def verify_webhook(self, *, body: bytes, signature: str) -> bool:
        expected = hmac.new(
            settings.PAYMENTS_WEBHOOK_SECRET.encode(), body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature or "")

    def parse_webhook(self, payload: dict) -> WebhookEventData:
        return WebhookEventData(
            event_id=payload["event_id"],
            kind=payload.get("kind", "payment"),
            reference=payload["reference"],
            status=payload["status"],
            raw=payload,
        )

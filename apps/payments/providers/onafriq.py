from __future__ import annotations

import hashlib
import hmac

import requests
from django.conf import settings

from .base import PaymentProvider, ProviderResult, WebhookEventData

# NOTE: endpoint paths and field names below are provisional and must be
# confirmed against Onafriq's API once access is granted. The interface,
# auth, and mapping are real; only the exact contract is pending.


class OnafriqProvider(PaymentProvider):
    name = "onafriq"

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {settings.ONAFRIQ_API_KEY}",
            "Content-Type": "application/json",
        }

    def _post(self, path: str, body: dict) -> dict:
        response = requests.post(
            f"{settings.ONAFRIQ_BASE_URL}{path}", json=body, headers=self._headers(), timeout=30
        )
        response.raise_for_status()
        return response.json()

    def collect(
        self, *, amount, currency, msisdn, network, reference, metadata=None
    ) -> ProviderResult:
        data = self._post(
            "/collections",
            {
                "amount": str(amount),
                "currency": currency,
                "msisdn": msisdn,
                "network": network,
                "reference": reference,
                "metadata": metadata or {},
            },
        )
        return ProviderResult(data.get("id", ""), data.get("status", "PENDING").upper(), data)

    def payout(
        self, *, amount, currency, msisdn, network, reference, metadata=None
    ) -> ProviderResult:
        data = self._post(
            "/payouts",
            {
                "amount": str(amount),
                "currency": currency,
                "msisdn": msisdn,
                "network": network,
                "reference": reference,
                "metadata": metadata or {},
            },
        )
        return ProviderResult(data.get("id", ""), data.get("status", "PENDING").upper(), data)

    def verify_webhook(self, *, body: bytes, signature: str) -> bool:
        expected = hmac.new(settings.ONAFRIQ_API_SECRET.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature or "")

    def parse_webhook(self, payload: dict) -> WebhookEventData:
        return WebhookEventData(
            event_id=payload["id"],
            kind=payload.get("type", "payment"),
            reference=payload.get("reference", ""),
            status=payload.get("status", "").upper(),
            raw=payload,
        )

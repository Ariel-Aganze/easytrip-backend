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

    def _headers(self, idempotency_key: str | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {settings.ONAFRIQ_API_KEY}",
            "Content-Type": "application/json",
        }
        if idempotency_key:
            # Our reference is unique per attempt: a retried request (timeout,
            # dropped connection) must never charge or pay twice.
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def _post(self, path: str, body: dict) -> dict:
        response = requests.post(
            f"{settings.ONAFRIQ_BASE_URL}{path}",
            json=body,
            headers=self._headers(idempotency_key=body.get("reference")),
            timeout=(5, 30),  # connect, read
        )
        response.raise_for_status()
        return response.json()

    def query_status(self, *, reference: str, kind: str = "payment") -> ProviderResult:
        path = "/collections" if kind == "payment" else "/payouts"
        response = requests.get(
            f"{settings.ONAFRIQ_BASE_URL}{path}/{reference}",
            headers=self._headers(),
            timeout=(5, 30),
        )
        response.raise_for_status()
        data = response.json()
        return ProviderResult(data.get("id", ""), data.get("status", "PENDING").upper(), data)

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

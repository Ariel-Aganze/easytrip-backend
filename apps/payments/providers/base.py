from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ProviderResult:
    provider_reference: str
    status: str  # "PENDING" | "SUCCESS" | "FAILED"
    raw: dict = field(default_factory=dict)


@dataclass
class WebhookEventData:
    event_id: str
    kind: str  # "payment" | "payout"
    reference: str  # our reference, echoed back by the provider
    status: str  # "PENDING" | "SUCCESS" | "FAILED"
    raw: dict = field(default_factory=dict)


class PaymentProvider(ABC):
    """The only interface the platform talks to. Onafriq is one implementation."""

    name = "base"

    @abstractmethod
    def collect(
        self, *, amount, currency, msisdn, network, reference, metadata=None
    ) -> ProviderResult: ...

    @abstractmethod
    def payout(
        self, *, amount, currency, msisdn, network, reference, metadata=None
    ) -> ProviderResult: ...

    @abstractmethod
    def verify_webhook(self, *, body: bytes, signature: str) -> bool: ...

    @abstractmethod
    def parse_webhook(self, payload: dict) -> WebhookEventData: ...

    def query_status(self, *, reference: str, kind: str = "payment") -> ProviderResult:
        """Ask the provider where a collection/payout stands (used when a webhook
        never arrives). Default: unknown, i.e. still PENDING."""
        return ProviderResult(provider_reference="", status="PENDING", raw={"unsupported": True})

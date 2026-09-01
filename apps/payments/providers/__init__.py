from django.conf import settings

from .base import PaymentProvider, ProviderResult, WebhookEventData
from .mock import MockProvider
from .onafriq import OnafriqProvider

__all__ = ["PaymentProvider", "ProviderResult", "WebhookEventData", "get_provider"]


def get_provider() -> PaymentProvider:
    if settings.PAYMENT_PROVIDER == "onafriq":
        return OnafriqProvider()
    return MockProvider()

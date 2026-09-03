from __future__ import annotations

import logging
from uuid import uuid4

from .base import ChannelResult, NotificationChannel

logger = logging.getLogger("easytrip.notifications")


class ConsoleChannel(NotificationChannel):
    """Dev/test channel: records the send instead of hitting a provider."""

    def __init__(self, key: str = "console"):
        self.key = key

    def send(self, *, to: str, subject: str, body: str) -> ChannelResult:
        logger.info("[%s] -> %s | %s | %s", self.key, to, subject, body)
        return ChannelResult(status="SENT", provider_reference=f"CONSOLE-{uuid4().hex[:8]}")

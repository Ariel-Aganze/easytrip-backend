from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ChannelResult:
    status: str  # "SENT" | "FAILED"
    provider_reference: str = ""
    raw: dict = field(default_factory=dict)


class NotificationChannel(ABC):
    key = "base"

    @abstractmethod
    def send(self, *, to: str, subject: str, body: str) -> ChannelResult: ...

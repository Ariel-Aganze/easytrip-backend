"""SMS through Africa's Talking (DRC, Rwanda, Uganda, Kenya).

Contract taken from the official SDK (github.com/AfricasTalkingLtd/africastalking-python):
POST https://api.africastalking.com/version1/messaging (sandbox host:
api.sandbox.africastalking.com when the username is "sandbox"), form fields
username / to / message / [from], headers apiKey + Accept: application/json.
Response: {"SMSMessageData": {"Recipients": [{"status": "Success",
"statusCode": 101, "messageId": "...", "number": "...", "cost": "..."}]}}.
"""

from __future__ import annotations

import requests
from django.conf import settings

from .base import ChannelResult, NotificationChannel

_SUCCESS_CODES = {100, 101, 102}  # processed / sent / queued


class AfricasTalkingSMSChannel(NotificationChannel):
    key = "SMS"

    def _url(self) -> str:
        host = (
            "api.sandbox.africastalking.com"
            if settings.AT_USERNAME == "sandbox"
            else "api.africastalking.com"
        )
        return f"https://{host}/version1/messaging"

    def send(self, *, to: str, subject: str, body: str) -> ChannelResult:
        data = {"username": settings.AT_USERNAME, "to": to, "message": body}
        if settings.AT_SENDER_ID:
            data["from"] = settings.AT_SENDER_ID
        try:
            resp = requests.post(
                self._url(),
                data=data,
                headers={"apiKey": settings.AT_API_KEY, "Accept": "application/json"},
                timeout=20,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # network / HTTP / bad JSON
            return ChannelResult(status="FAILED", raw={"error": str(exc)[:255]})

        recipients = (payload.get("SMSMessageData") or {}).get("Recipients") or []
        if not recipients:
            message = (payload.get("SMSMessageData") or {}).get("Message", "no recipients")
            return ChannelResult(status="FAILED", raw={"error": str(message)[:255], **payload})
        first = recipients[0]
        ok = first.get("statusCode") in _SUCCESS_CODES or first.get("status") == "Success"
        if not ok:
            return ChannelResult(
                status="FAILED", raw={"error": str(first.get("status")), **payload}
            )
        return ChannelResult(
            status="SENT", provider_reference=first.get("messageId", ""), raw=payload
        )

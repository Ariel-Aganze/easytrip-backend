"""Push notifications through Firebase Cloud Messaging (HTTP v1).

- Send: POST https://fcm.googleapis.com/v1/projects/{project_id}/messages:send
  body {"message": {"token": ..., "notification": {"title", "body"}, "data": {...}}}
- Auth: OAuth2 access token from a service account, scope
  https://www.googleapis.com/auth/firebase.messaging, obtained with the JWT
  bearer flow (RS256 JWT {iss, scope, aud=https://oauth2.googleapis.com/token,
  iat, exp<=iat+3600}, POSTed form-encoded as grant_type=
  urn:ietf:params:oauth:grant-type:jwt-bearer & assertion=<jwt>).
- A 404 UNREGISTERED reply means the app was uninstalled / token rotated: the
  device token is deactivated so we stop sending to it.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import jwt
import requests
from django.conf import settings

from .base import ChannelResult, NotificationChannel

TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

_lock = threading.Lock()
_cached: dict = {"token": None, "expires": 0.0}


def _service_account() -> dict:
    raw = settings.FCM_SERVICE_ACCOUNT
    if not raw:
        raise RuntimeError("FCM_SERVICE_ACCOUNT is not configured.")
    text = raw if raw.lstrip().startswith("{") else Path(raw).read_text()
    return json.loads(text)


def _access_token() -> str:
    with _lock:
        if _cached["token"] and _cached["expires"] - 60 > time.time():
            return _cached["token"]
        account = _service_account()
        now = int(time.time())
        assertion = jwt.encode(
            {
                "iss": account["client_email"],
                "scope": SCOPE,
                "aud": TOKEN_URL,
                "iat": now,
                "exp": now + 3600,
            },
            account["private_key"],
            algorithm="RS256",
            headers={"kid": account.get("private_key_id")}
            if account.get("private_key_id")
            else None,
        )
        resp = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        _cached["token"] = data["access_token"]
        _cached["expires"] = time.time() + int(data.get("expires_in", 3600))
        return _cached["token"]


def _deactivate(token: str) -> None:
    from apps.notifications.models import DeviceToken

    DeviceToken.objects.filter(token=token).update(is_active=False)


class FCMPushChannel(NotificationChannel):
    key = "PUSH"

    def send(self, *, to: str, subject: str, body: str) -> ChannelResult:
        try:
            account = _service_account()
            project = settings.FCM_PROJECT_ID or account["project_id"]
            resp = requests.post(
                f"https://fcm.googleapis.com/v1/projects/{project}/messages:send",
                json={"message": {"token": to, "notification": {"title": subject, "body": body}}},
                headers={"Authorization": f"Bearer {_access_token()}"},
                timeout=20,
            )
        except Exception as exc:
            return ChannelResult(status="FAILED", raw={"error": str(exc)[:255]})

        if resp.status_code == 200:
            name = resp.json().get("name", "")
            return ChannelResult(status="SENT", provider_reference=name, raw={"name": name})
        detail = resp.text[:500]
        if resp.status_code == 404 and "UNREGISTERED" in detail:
            _deactivate(to)
        return ChannelResult(
            status="FAILED", raw={"error": f"FCM {resp.status_code}: {detail}"[:255]}
        )

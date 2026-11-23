"""Real provider channels with HTTP mocked: Africa's Talking SMS and FCM v1."""

import json
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model

from apps.notifications.channels import fcm, get_channel
from apps.notifications.channels.africastalking import AfricasTalkingSMSChannel
from apps.notifications.channels.fcm import FCMPushChannel
from apps.notifications.models import DeviceToken

pytestmark = pytest.mark.django_db


class _Resp(SimpleNamespace):
    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


@pytest.fixture
def calls(monkeypatch):
    """Record requests.post calls; reply from a queue of _Resp."""
    sent, replies = [], []

    def fake_post(url, **kwargs):
        sent.append((url, kwargs))
        return replies.pop(0)

    monkeypatch.setattr("requests.post", fake_post)
    return SimpleNamespace(sent=sent, replies=replies)


# --- Africa's Talking -------------------------------------------------------
def test_africastalking_success(settings, calls):
    settings.AT_USERNAME, settings.AT_API_KEY, settings.AT_SENDER_ID = "easytrip", "k3y", "EASYTRIP"
    calls.replies.append(_Resp(status_code=201, payload={"SMSMessageData": {"Message": "Sent to 1/1", "Recipients": [
        {"statusCode": 101, "number": "+243990000001", "status": "Success", "cost": "USD 0.02", "messageId": "ATPid_1"}
    ]}}))  # fmt: skip

    result = AfricasTalkingSMSChannel().send(
        to="+243990000001", subject="", body="Your code is 123456"
    )

    assert result.status == "SENT" and result.provider_reference == "ATPid_1"
    url, kwargs = calls.sent[0]
    assert url == "https://api.africastalking.com/version1/messaging"
    assert kwargs["data"] == {
        "username": "easytrip",
        "to": "+243990000001",
        "message": "Your code is 123456",
        "from": "EASYTRIP",
    }
    assert kwargs["headers"] == {"apiKey": "k3y", "Accept": "application/json"}


def test_africastalking_sandbox_host_and_rejected_number(settings, calls):
    settings.AT_USERNAME, settings.AT_SENDER_ID = "sandbox", ""
    calls.replies.append(_Resp(status_code=201, payload={"SMSMessageData": {"Recipients": [
        {"statusCode": 403, "number": "+1555", "status": "InvalidPhoneNumber", "messageId": "None"}
    ]}}))  # fmt: skip
    result = AfricasTalkingSMSChannel().send(to="+1555", subject="", body="x")
    assert result.status == "FAILED" and result.raw["error"] == "InvalidPhoneNumber"
    assert calls.sent[0][0].startswith("https://api.sandbox.africastalking.com/")
    assert "from" not in calls.sent[0][1]["data"]


def test_africastalking_network_error_is_a_failure(settings, monkeypatch):
    def boom(*a, **k):
        raise ConnectionError("down")

    monkeypatch.setattr("requests.post", boom)
    assert AfricasTalkingSMSChannel().send(to="+243", subject="", body="x").status == "FAILED"


def test_provider_selection(settings):
    settings.NOTIFICATIONS_FORCE_CONSOLE = False
    settings.SMS_PROVIDER = "africastalking"
    settings.PUSH_PROVIDER = "fcm"
    assert isinstance(get_channel("SMS"), AfricasTalkingSMSChannel)
    assert isinstance(get_channel("PUSH"), FCMPushChannel)
    settings.SMS_PROVIDER = "nope"
    with pytest.raises(ValueError, match="Unknown SMS provider"):
        get_channel("SMS")


# --- Firebase Cloud Messaging -----------------------------------------------
@pytest.fixture
def service_account(settings):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    account = {
        "project_id": "easytrip-test",
        "client_email": "push@easytrip-test.iam.gserviceaccount.com",
        "private_key": pem,
        "private_key_id": "kid-1",
    }
    settings.FCM_SERVICE_ACCOUNT = json.dumps(account)
    settings.FCM_PROJECT_ID = ""
    fcm._cached.update(token=None, expires=0.0)
    yield SimpleNamespace(public=key.public_key(), account=account)
    fcm._cached.update(token=None, expires=0.0)


def test_fcm_sends_with_service_account_token(service_account, calls):
    calls.replies += [
        _Resp(
            status_code=200,
            payload={"access_token": "ya29.abc", "expires_in": 3599, "token_type": "Bearer"},
        ),
        _Resp(status_code=200, payload={"name": "projects/easytrip-test/messages/0:1"}),
        _Resp(status_code=200, payload={"name": "projects/easytrip-test/messages/0:2"}),
    ]
    channel = FCMPushChannel()
    first = channel.send(to="device-token-1", subject="Booking confirmed", body="Goma → Kigali")
    channel.send(to="device-token-2", subject="t", body="b")  # reuses the access token

    assert first.status == "SENT" and first.provider_reference.endswith("0:1")
    token_url, token_call = calls.sent[0]
    assert token_url == "https://oauth2.googleapis.com/token"
    assert token_call["data"]["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
    claims = jwt.decode(
        token_call["data"]["assertion"], service_account.public, algorithms=["RS256"],
        audience="https://oauth2.googleapis.com/token",
    )  # fmt: skip
    assert claims["iss"] == service_account.account["client_email"]
    assert claims["scope"] == "https://www.googleapis.com/auth/firebase.messaging"
    assert claims["exp"] - claims["iat"] == 3600
    assert jwt.get_unverified_header(token_call["data"]["assertion"])["kid"] == "kid-1"

    send_url, send_call = calls.sent[1]
    assert send_url == "https://fcm.googleapis.com/v1/projects/easytrip-test/messages:send"
    assert send_call["json"] == {
        "message": {
            "token": "device-token-1",
            "notification": {"title": "Booking confirmed", "body": "Goma → Kigali"},
        }
    }
    assert send_call["headers"]["Authorization"] == "Bearer ya29.abc"
    assert len(calls.sent) == 3  # 1 token exchange, 2 sends


def test_fcm_unregistered_token_is_deactivated(service_account, calls):
    user = get_user_model().objects.create_user(
        phone_number="+243990001234", full_name="U", password="x"
    )
    DeviceToken.objects.create(user=user, token="old-token", platform="ANDROID")
    calls.replies += [
        _Resp(status_code=200, payload={"access_token": "ya29.abc", "expires_in": 3600}),
        _Resp(
            status_code=404,
            payload={},
            text='{"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}}',
        ),
    ]
    result = FCMPushChannel().send(to="old-token", subject="t", body="b")
    assert result.status == "FAILED"
    assert DeviceToken.objects.get(token="old-token").is_active is False


def test_fcm_not_configured_fails_cleanly(settings):
    settings.FCM_SERVICE_ACCOUNT = ""
    assert FCMPushChannel().send(to="t", subject="s", body="b").status == "FAILED"

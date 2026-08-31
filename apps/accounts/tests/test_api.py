import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def test_register_creates_customer(client):
    resp = client.post(
        reverse("accounts:register"),
        {"phone_number": "+243991234567", "full_name": "Ariel", "password": "str0ngPass!"},
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["role"] == "CUSTOMER"
    assert User.objects.filter(phone_number="+243991234567").exists()


def test_register_rejects_duplicate_phone(client):
    User.objects.create_user(phone_number="+243991234567", full_name="A", password="str0ngPass!")
    resp = client.post(
        reverse("accounts:register"),
        {"phone_number": "+243991234567", "full_name": "B", "password": "str0ngPass!"},
        format="json",
    )
    assert resp.status_code == 400


def test_login_returns_tokens_and_user(client):
    User.objects.create_user(
        phone_number="+243991234567", full_name="Ariel", password="str0ngPass!"
    )
    resp = client.post(
        reverse("accounts:login"),
        {"phone_number": "+243991234567", "password": "str0ngPass!"},
        format="json",
    )
    assert resp.status_code == 200
    assert "access" in resp.data and "refresh" in resp.data
    assert resp.data["user"]["phone_number"] == "+243991234567"


def test_me_requires_authentication(client):
    assert client.get(reverse("accounts:me")).status_code == 401


def test_me_returns_current_user(client):
    user = User.objects.create_user(
        phone_number="+243991234567", full_name="Ariel", password="str0ngPass!"
    )
    client.force_authenticate(user=user)
    resp = client.get(reverse("accounts:me"))
    assert resp.status_code == 200
    assert resp.data["full_name"] == "Ariel"

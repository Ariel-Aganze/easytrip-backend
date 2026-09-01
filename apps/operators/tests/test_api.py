import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from apps.operators.models import Operator

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def operator_user():
    return User.objects.create_user(
        phone_number="+243990000010",
        full_name="Op User",
        password="str0ngPass!",
        role=User.Role.OPERATOR,
    )


@pytest.fixture
def admin_user():
    return User.objects.create_superuser(
        phone_number="+243990000099", full_name="Admin", password="str0ngPass!"
    )


def _create_profile(client, user):
    client.force_authenticate(user=user)
    return client.post(
        reverse("operators:create"),
        {
            "operator_type": "COMPANY",
            "legal_name": "ABC Transport Ltd",
            "display_name": "ABC Transport",
            "country": "CD",
            "contact_email": "abc@example.com",
            "contact_phone": "+243990000010",
        },
        format="json",
    )


def test_create_profile_sets_operator_role(client, operator_user):
    resp = _create_profile(client, operator_user)
    assert resp.status_code == 201
    operator_user.refresh_from_db()
    assert operator_user.role == User.Role.OPERATOR


def test_submit_requires_documents_and_payout(client, operator_user):
    _create_profile(client, operator_user)
    resp = client.post(reverse("operators:submit"))
    assert resp.status_code == 400


def test_full_onboarding_then_admin_approval(client, operator_user, admin_user):
    _create_profile(client, operator_user)

    doc = SimpleUploadedFile("reg.pdf", b"%PDF-1.4 test", content_type="application/pdf")
    assert (
        client.post(
            reverse("operators:documents"),
            {"document_type": "BUSINESS_REGISTRATION", "file": doc},
            format="multipart",
        ).status_code
        == 201
    )

    assert (
        client.post(
            reverse("operators:payout-accounts"),
            {
                "provider": "MPESA",
                "msisdn": "+243990000010",
                "account_name": "ABC",
                "currency": "CDF",
            },
            format="json",
        ).status_code
        == 201
    )

    submit = client.post(reverse("operators:submit"))
    assert submit.status_code == 200
    assert submit.data["status"] == "PENDING"

    operator = Operator.objects.get(user=operator_user)

    # A non-admin cannot approve
    client.force_authenticate(user=operator_user)
    assert client.post(reverse("operators_admin:approve", args=[operator.id])).status_code == 403

    # Admin approves
    client.force_authenticate(user=admin_user)
    approve = client.post(reverse("operators_admin:approve", args=[operator.id]))
    assert approve.status_code == 200
    assert approve.data["status"] == "APPROVED"
    operator.refresh_from_db()
    assert operator.can_sell


def test_reject_requires_reason(client, operator_user, admin_user):
    _create_profile(client, operator_user)
    operator = Operator.objects.get(user=operator_user)
    operator.status = Operator.Status.PENDING
    operator.save()
    client.force_authenticate(user=admin_user)
    resp = client.post(reverse("operators_admin:reject", args=[operator.id]), {}, format="json")
    assert resp.status_code == 400

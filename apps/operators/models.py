from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import phone_validator
from apps.common.models import BaseModel


class Operator(BaseModel):
    """A transport company or individual operator. Cannot sell until APPROVED."""

    class Type(models.TextChoices):
        COMPANY = "COMPANY", _("Company")
        INDIVIDUAL = "INDIVIDUAL", _("Individual")

    class Status(models.TextChoices):
        DRAFT = "DRAFT", _("Draft")
        PENDING = "PENDING", _("Pending review")
        APPROVED = "APPROVED", _("Approved")
        REJECTED = "REJECTED", _("Rejected")
        SUSPENDED = "SUSPENDED", _("Suspended")

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="operator"
    )
    operator_type = models.CharField(max_length=16, choices=Type.choices)
    legal_name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255)
    country = models.ForeignKey("geo.Country", on_delete=models.PROTECT, related_name="operators")
    address = models.CharField(max_length=255, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=16, blank=True)

    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    rejection_reason = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="operators_verified",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.display_name} [{self.status}]"

    @property
    def can_sell(self) -> bool:
        return self.status == self.Status.APPROVED


def operator_document_path(instance: OperatorDocument, filename: str) -> str:
    return f"operators/{instance.operator_id}/documents/{filename}"


class OperatorDocument(BaseModel):
    """A KYC / verification document uploaded by an operator."""

    class DocumentType(models.TextChoices):
        NATIONAL_ID = "NATIONAL_ID", _("National ID")
        BUSINESS_REGISTRATION = "BUSINESS_REGISTRATION", _("Business registration")
        TRANSPORT_LICENSE = "TRANSPORT_LICENSE", _("Transport licence")
        INSURANCE = "INSURANCE", _("Insurance")
        OTHER = "OTHER", _("Other")

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        APPROVED = "APPROVED", _("Approved")
        REJECTED = "REJECTED", _("Rejected")

    operator = models.ForeignKey(Operator, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=32, choices=DocumentType.choices)
    file = models.FileField(upload_to=operator_document_path)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.document_type} ({self.operator_id})"


class PayoutAccount(BaseModel):
    """A Mobile Money account where an operator's revenue is paid out."""

    class Provider(models.TextChoices):
        MPESA = "MPESA", "M-Pesa"
        AIRTEL_MONEY = "AIRTEL_MONEY", "Airtel Money"
        ORANGE_MONEY = "ORANGE_MONEY", "Orange Money"
        MTN_MOMO = "MTN_MOMO", "MTN MoMo"

    operator = models.ForeignKey(Operator, on_delete=models.CASCADE, related_name="payout_accounts")
    provider = models.CharField(max_length=16, choices=Provider.choices)
    msisdn = models.CharField(_("Mobile Money number"), max_length=16, validators=[phone_validator])
    account_name = models.CharField(max_length=255)
    currency = models.ForeignKey(
        "geo.Currency", on_delete=models.PROTECT, related_name="payout_accounts"
    )
    is_default = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["operator", "provider", "msisdn"],
                name="uq_payout_operator_provider_msisdn",
            ),
            # A partial unique index: at most one default account per operator.
            models.UniqueConstraint(
                fields=["operator"],
                condition=models.Q(is_default=True),
                name="uq_one_default_payout_per_operator",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.msisdn}"


# 📄 apps/operators/models.py   → ADD at the end of the file
class AgentMembership(BaseModel):
    """Links an agent (user) to an operator they may act for (scan, manifests)."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", _("Active")
        REVOKED = "REVOKED", _("Revoked")

    operator = models.ForeignKey(
        Operator, on_delete=models.CASCADE, related_name="agent_memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_memberships"
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.ACTIVE, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agents_added",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["operator", "user"],
                condition=models.Q(status="ACTIVE"),
                name="uq_active_agent_membership",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} @ {self.operator_id} [{self.status}]"

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import ApplicationError

from .models import Operator, OperatorDocument, PayoutAccount


@transaction.atomic
def create_operator(
    *,
    user,
    operator_type,
    legal_name,
    display_name,
    country,
    address="",
    contact_email="",
    contact_phone="",
) -> Operator:
    if hasattr(user, "operator"):
        raise ApplicationError("This user already has an operator profile.")
    operator = Operator.objects.create(
        user=user,
        operator_type=operator_type,
        legal_name=legal_name,
        display_name=display_name,
        country=country,
        address=address,
        contact_email=contact_email,
        contact_phone=contact_phone,
    )
    if user.role != user.Role.OPERATOR:
        user.role = user.Role.OPERATOR
        user.save(update_fields=["role"])
    return operator


@transaction.atomic
def update_operator(*, operator: Operator, **fields) -> Operator:
    if operator.status not in (Operator.Status.DRAFT, Operator.Status.REJECTED):
        raise ApplicationError("Profile can only be edited while in draft or after rejection.")
    for key, value in fields.items():
        setattr(operator, key, value)
    operator.save()
    return operator


@transaction.atomic
def submit_operator_for_review(*, operator: Operator) -> Operator:
    if operator.status not in (Operator.Status.DRAFT, Operator.Status.REJECTED):
        raise ApplicationError("Only a draft or rejected profile can be submitted.")
    if not operator.documents.exists():
        raise ApplicationError("Upload at least one identification document before submitting.")
    if not operator.payout_accounts.exists():
        raise ApplicationError("Add a payout account before submitting.")
    operator.status = Operator.Status.PENDING
    operator.submitted_at = timezone.now()
    operator.rejection_reason = ""
    operator.save(update_fields=["status", "submitted_at", "rejection_reason", "updated_at"])
    return operator


@transaction.atomic
def approve_operator(*, operator: Operator, admin) -> Operator:
    if operator.status != Operator.Status.PENDING:
        raise ApplicationError("Only a pending operator can be approved.")
    operator.status = Operator.Status.APPROVED
    operator.verified_at = timezone.now()
    operator.verified_by = admin
    operator.rejection_reason = ""
    operator.save(
        update_fields=["status", "verified_at", "verified_by", "rejection_reason", "updated_at"]
    )
    return operator


@transaction.atomic
def reject_operator(*, operator: Operator, admin, reason: str) -> Operator:
    if operator.status != Operator.Status.PENDING:
        raise ApplicationError("Only a pending operator can be rejected.")
    if not reason:
        raise ApplicationError("A rejection reason is required.")
    operator.status = Operator.Status.REJECTED
    operator.rejection_reason = reason
    operator.verified_by = admin
    operator.save(update_fields=["status", "rejection_reason", "verified_by", "updated_at"])
    return operator


@transaction.atomic
def suspend_operator(*, operator: Operator, admin) -> Operator:
    if operator.status != Operator.Status.APPROVED:
        raise ApplicationError("Only an approved operator can be suspended.")
    operator.status = Operator.Status.SUSPENDED
    operator.verified_by = admin
    operator.save(update_fields=["status", "verified_by", "updated_at"])
    return operator


@transaction.atomic
def reactivate_operator(*, operator: Operator, admin) -> Operator:
    if operator.status != Operator.Status.SUSPENDED:
        raise ApplicationError("Only a suspended operator can be reactivated.")
    operator.status = Operator.Status.APPROVED
    operator.verified_by = admin
    operator.save(update_fields=["status", "verified_by", "updated_at"])
    return operator


@transaction.atomic
def add_document(*, operator: Operator, document_type: str, file) -> OperatorDocument:
    return OperatorDocument.objects.create(
        operator=operator, document_type=document_type, file=file
    )


@transaction.atomic
def add_payout_account(
    *, operator: Operator, provider, msisdn, account_name, currency, is_default=False
) -> PayoutAccount:
    make_default = is_default or not operator.payout_accounts.exists()
    if make_default:
        operator.payout_accounts.filter(is_default=True).update(is_default=False)
    return PayoutAccount.objects.create(
        operator=operator,
        provider=provider,
        msisdn=msisdn,
        account_name=account_name,
        currency=currency,
        is_default=make_default,
    )

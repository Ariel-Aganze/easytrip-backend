from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import ApplicationError

from .models import AgentMembership, Operator, OperatorDocument, PayoutAccount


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
        raise ApplicationError(_("This user already has an operator profile."))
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
        raise ApplicationError(_("Profile can only be edited while in draft or after rejection."))
    for key, value in fields.items():
        setattr(operator, key, value)
    operator.save()
    return operator


@transaction.atomic
def submit_operator_for_review(*, operator: Operator) -> Operator:
    if operator.status not in (Operator.Status.DRAFT, Operator.Status.REJECTED):
        raise ApplicationError(_("Only a draft or rejected profile can be submitted."))
    if not operator.documents.exists():
        raise ApplicationError(_("Upload at least one identification document before submitting."))
    if not operator.payout_accounts.exists():
        raise ApplicationError(_("Add a payout account before submitting."))
    operator.status = Operator.Status.PENDING
    operator.submitted_at = timezone.now()
    operator.rejection_reason = ""
    operator.save(update_fields=["status", "submitted_at", "rejection_reason", "updated_at"])
    return operator


@transaction.atomic
def approve_operator(*, operator: Operator, admin) -> Operator:
    if operator.status != Operator.Status.PENDING:
        raise ApplicationError(_("Only a pending operator can be approved."))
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
        raise ApplicationError(_("Only a pending operator can be rejected."))
    if not reason:
        raise ApplicationError(_("A rejection reason is required."))
    operator.status = Operator.Status.REJECTED
    operator.rejection_reason = reason
    operator.verified_by = admin
    operator.save(update_fields=["status", "rejection_reason", "verified_by", "updated_at"])
    return operator


@transaction.atomic
def suspend_operator(*, operator: Operator, admin) -> Operator:
    if operator.status != Operator.Status.APPROVED:
        raise ApplicationError(_("Only an approved operator can be suspended."))
    operator.status = Operator.Status.SUSPENDED
    operator.verified_by = admin
    operator.save(update_fields=["status", "verified_by", "updated_at"])
    return operator


@transaction.atomic
def reactivate_operator(*, operator: Operator, admin) -> Operator:
    if operator.status != Operator.Status.SUSPENDED:
        raise ApplicationError(_("Only a suspended operator can be reactivated."))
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
    networks = operator.country.payment_networks
    if networks and provider not in networks:
        raise ApplicationError(
            _("%(provider)s is not available in %(name)s. Choose one of: %(value4)s.")
            % {"provider": provider, "name": operator.country.name, "value4": ", ".join(networks)}
        )
    if not msisdn.startswith(operator.country.calling_code):
        raise ApplicationError(
            _("The Mobile Money number must be a %(name)s number (%(calling_code)s…).")
            % {"name": operator.country.name, "calling_code": operator.country.calling_code}
        )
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


@transaction.atomic
def add_agent(*, operator: Operator, phone_number: str, added_by) -> AgentMembership:
    User = get_user_model()
    user = User.objects.filter(phone_number=phone_number).first()
    if user is None:
        raise ApplicationError(_("No user with this phone number. Ask them to register first."))
    if user.id == operator.user_id:
        raise ApplicationError(_("You cannot add yourself as an agent."))
    if AgentMembership.objects.filter(
        operator=operator, user=user, status=AgentMembership.Status.ACTIVE
    ).exists():
        raise ApplicationError(_("This agent is already active."))
    membership = AgentMembership.objects.create(operator=operator, user=user, created_by=added_by)
    if user.role == user.Role.CUSTOMER:
        user.role = user.Role.AGENT
        user.save(update_fields=["role"])
    return membership


@transaction.atomic
def revoke_agent(*, operator: Operator, membership: AgentMembership) -> AgentMembership:
    if membership.operator_id != operator.id:
        raise ApplicationError(_("This agent does not belong to your operator."))
    if membership.status != AgentMembership.Status.ACTIVE:
        return membership
    membership.status = AgentMembership.Status.REVOKED
    membership.save(update_fields=["status", "updated_at"])
    user = membership.user
    still_agent = AgentMembership.objects.filter(
        user=user, status=AgentMembership.Status.ACTIVE
    ).exists()
    if not still_agent and user.role == user.Role.AGENT:
        user.role = user.Role.CUSTOMER
        user.save(update_fields=["role"])
    return membership


@transaction.atomic
def review_document(
    *, document: OperatorDocument, approve: bool, note: str = ""
) -> OperatorDocument:
    """Approve or reject one KYC document (SRS §23). A rejection needs a note
    so the operator knows what to fix and re-upload."""
    if not approve and not note.strip():
        raise ApplicationError(_("A note is required when rejecting a document."))
    document.status = (
        OperatorDocument.Status.APPROVED if approve else OperatorDocument.Status.REJECTED
    )
    document.note = note.strip()[:255]
    document.save(update_fields=["status", "note", "updated_at"])
    return document

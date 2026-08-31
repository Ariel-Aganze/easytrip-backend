from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction

User = get_user_model()


@transaction.atomic
def register_user(
    *,
    phone_number: str,
    full_name: str,
    password: str,
    email: str | None = None,
    role: str = User.Role.CUSTOMER,
) -> User:
    """Create a new account. Business rule: public sign-up may only create
    Customer or Operator accounts — Agents and Administrators are provisioned
    internally."""
    return User.objects.create_user(
        phone_number=phone_number,
        full_name=full_name,
        password=password,
        email=email or None,
        role=role,
    )

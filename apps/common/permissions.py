"""Role-based DRF permissions, used across every app."""

from __future__ import annotations

from rest_framework.permissions import BasePermission


class _RolePermission(BasePermission):
    role: str = ""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.role == self.role)


class IsAdministrator(_RolePermission):
    role = "ADMIN"


class IsOperator(_RolePermission):
    role = "OPERATOR"


class IsAgent(_RolePermission):
    role = "AGENT"


class IsCustomer(_RolePermission):
    role = "CUSTOMER"

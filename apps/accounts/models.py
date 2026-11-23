from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .managers import UserManager

# E.164 international format, e.g. +243991234567
phone_validator = RegexValidator(
    regex=r"^\+?[1-9]\d{7,14}$",
    message=_("Enter a valid international phone number (E.164), e.g. +243991234567."),
)


class User(AbstractBaseUser, PermissionsMixin):
    """Platform user. One account, one of four roles."""

    class Role(models.TextChoices):
        CUSTOMER = "CUSTOMER", _("Customer")
        OPERATOR = "OPERATOR", _("Operator")
        AGENT = "AGENT", _("Agent")
        ADMIN = "ADMIN", _("Administrator")

    phone_number = models.CharField(
        _("phone number"),
        max_length=16,
        unique=True,
        validators=[phone_validator],
        help_text=_("International format, e.g. +243991234567."),
    )
    email = models.EmailField(_("email address"), unique=True, null=True, blank=True)
    full_name = models.CharField(_("full name"), max_length=255)
    role = models.CharField(_("role"), max_length=20, choices=Role.choices, default=Role.CUSTOMER)

    phone_verified = models.BooleanField(
        _("phone verified"), default=False, help_text=_("Confirmed by an SMS code.")
    )
    phone_verified_at = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(_("active"), default=True)
    is_staff = models.BooleanField(_("staff status"), default=False)
    date_joined = models.DateTimeField(_("date joined"), default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "phone_number"
    REQUIRED_FIELDS = ["full_name"]  # prompted by createsuperuser

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["-date_joined"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.phone_number})"

    @property
    def is_customer(self) -> bool:
        return self.role == self.Role.CUSTOMER

    @property
    def is_operator(self) -> bool:
        return self.role == self.Role.OPERATOR

    @property
    def is_agent(self) -> bool:
        return self.role == self.Role.AGENT

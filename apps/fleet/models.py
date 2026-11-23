from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, TimeStampedModel


class VehicleType(TimeStampedModel):
    """Platform-level vehicle category (reference data). Natural key = code."""

    code = models.CharField(primary_key=True, max_length=20)  # BUS, MINIBUS, TAXI, ...
    name = models.CharField(max_length=64)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Vehicle(BaseModel):
    """A vehicle owned by an operator."""

    class SeatSelectionMode(models.TextChoices):
        FREE = "FREE", _("Customer chooses seat")
        AUTO = "AUTO", _("Seat assigned automatically")

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", _("Active")
        INACTIVE = "INACTIVE", _("Inactive")
        MAINTENANCE = "MAINTENANCE", _("Maintenance")
        SUSPENDED = "SUSPENDED", _("Suspended by admin")  # only an admin can lift it

    operator = models.ForeignKey(
        "operators.Operator", on_delete=models.CASCADE, related_name="vehicles"
    )
    vehicle_type = models.ForeignKey(VehicleType, on_delete=models.PROTECT, related_name="vehicles")
    brand = models.CharField(max_length=64)
    model_name = models.CharField(_("model"), max_length=64)
    registration_number = models.CharField(max_length=32, unique=True)
    capacity = models.PositiveIntegerField(
        help_text=_("Total seats; kept in sync with the seat map.")
    )
    amenities = models.JSONField(default=list, blank=True)  # e.g. ["AC", "WIFI", "USB"]
    seat_selection_mode = models.CharField(
        max_length=8, choices=SeatSelectionMode.choices, default=SeatSelectionMode.AUTO
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    is_verified = models.BooleanField(
        default=False, help_text=_("Set by an administrator after document checks.")
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.brand} {self.model_name} ({self.registration_number})"


class Seat(BaseModel):
    """A single numbered seat in a vehicle's layout."""

    class SeatClass(models.TextChoices):
        STANDARD = "STANDARD", _("Standard")
        VIP = "VIP", _("VIP")
        PREMIUM = "PREMIUM", _("Premium")

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="seats")
    number = models.CharField(max_length=8)  # label shown to the passenger, e.g. "14"
    row = models.PositiveSmallIntegerField()  # grid coordinates for the seat map
    column = models.PositiveSmallIntegerField()
    seat_class = models.CharField(
        max_length=12, choices=SeatClass.choices, default=SeatClass.STANDARD
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["row", "column"]
        constraints = [
            models.UniqueConstraint(fields=["vehicle", "number"], name="uq_seat_vehicle_number"),
        ]

    def __str__(self) -> str:
        return f"{self.vehicle_id}:{self.number}"


class Driver(BaseModel):
    """A driver employed by an operator (SRS §21 'chauffeurs'), assignable to trips."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", _("Active")
        INACTIVE = "INACTIVE", _("Inactive")

    operator = models.ForeignKey(
        "operators.Operator", on_delete=models.CASCADE, related_name="drivers"
    )
    full_name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=16, blank=True)
    license_number = models.CharField(max_length=64)
    license_expiry = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["operator", "license_number"], name="uq_driver_operator_license"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.license_number})"

    @property
    def license_valid(self) -> bool:
        from django.utils import timezone

        return self.license_expiry is None or self.license_expiry >= timezone.localdate()

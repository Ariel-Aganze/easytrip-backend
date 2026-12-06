from __future__ import annotations

from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import ApplicationError

from .models import Seat, Vehicle


@transaction.atomic
def create_vehicle(
    *,
    operator,
    vehicle_type,
    brand,
    model_name,
    registration_number,
    capacity,
    amenities=None,
    seat_selection_mode=Vehicle.SeatSelectionMode.AUTO,
    status=Vehicle.Status.ACTIVE,
) -> Vehicle:
    return Vehicle.objects.create(
        operator=operator,
        vehicle_type=vehicle_type,
        brand=brand,
        model_name=model_name,
        registration_number=registration_number,
        capacity=capacity,
        amenities=amenities or [],
        seat_selection_mode=seat_selection_mode,
        status=status,
    )


@transaction.atomic
def update_vehicle(*, vehicle: Vehicle, **fields) -> Vehicle:
    new_status = fields.get("status", vehicle.status)
    if vehicle.status == Vehicle.Status.SUSPENDED and new_status != Vehicle.Status.SUSPENDED:
        raise ApplicationError(_("This vehicle was suspended by an administrator."))
    if new_status == Vehicle.Status.SUSPENDED and vehicle.status != Vehicle.Status.SUSPENDED:
        raise ApplicationError(_("Only an administrator can suspend a vehicle."))
    for key, value in fields.items():
        setattr(vehicle, key, value)
    vehicle.save()
    return vehicle


@transaction.atomic
def configure_seats(*, vehicle: Vehicle, layout: list[list[str | None]]):
    """Replace a vehicle's seat map from a grid.

    `layout` is a list of rows; each cell is a seat label or null (aisle/gap).
    Capacity is set to the number of real seats so the two can never diverge.
    """
    labels = [str(cell) for row in layout for cell in row if cell]
    if not labels:
        raise ApplicationError(_("The seat layout must contain at least one seat."))
    if len(labels) != len(set(labels)):
        raise ApplicationError(_("Seat labels must be unique within a vehicle."))

    vehicle.seats.all().delete()
    seats = [
        Seat(vehicle=vehicle, number=str(cell), row=r, column=c)
        for r, row in enumerate(layout)
        for c, cell in enumerate(row)
        if cell
    ]
    Seat.objects.bulk_create(seats)
    vehicle.capacity = len(seats)
    vehicle.save(update_fields=["capacity", "updated_at"])
    return vehicle.seats.all()


@transaction.atomic
def admin_set_vehicle_verification(*, vehicle: Vehicle, verified: bool) -> Vehicle:
    vehicle.is_verified = verified
    vehicle.save(update_fields=["is_verified", "updated_at"])
    return vehicle


@transaction.atomic
def admin_suspend_vehicle(*, vehicle: Vehicle) -> Vehicle:
    """Blocks publishing new trips with this vehicle. Trips already published
    keep running; an admin cancels those explicitly if needed."""
    vehicle.status = Vehicle.Status.SUSPENDED
    vehicle.save(update_fields=["status", "updated_at"])
    return vehicle


@transaction.atomic
def admin_reinstate_vehicle(*, vehicle: Vehicle) -> Vehicle:
    if vehicle.status != Vehicle.Status.SUSPENDED:
        raise ApplicationError(_("This vehicle is not suspended."))
    vehicle.status = Vehicle.Status.ACTIVE
    vehicle.save(update_fields=["status", "updated_at"])
    return vehicle

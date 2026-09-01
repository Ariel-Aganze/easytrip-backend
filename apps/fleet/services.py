from __future__ import annotations

from django.db import transaction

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
        raise ApplicationError("The seat layout must contain at least one seat.")
    if len(labels) != len(set(labels)):
        raise ApplicationError("Seat labels must be unique within a vehicle.")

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

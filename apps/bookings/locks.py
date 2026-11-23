"""Redis-backed temporary seat holds. Acquire is atomic (SET NX); a hold
frees itself when its TTL lapses, so an abandoned checkout never sticks."""

from __future__ import annotations

from apps.common.redis import get_redis


def _key(trip_id, seat_number: str) -> str:
    return f"easytrip:hold:{trip_id}:{seat_number}"


def is_held(trip_id, seat_number: str) -> bool:
    return bool(get_redis().exists(_key(trip_id, seat_number)))


def held_by(trip_id, seat_number: str) -> str | None:
    """The booking reference currently holding a seat, if any."""
    return get_redis().get(_key(trip_id, seat_number))


def acquire_holds(trip_id, seat_numbers: list[str], reference: str, ttl: int):
    """Grab all seats atomically-ish: on the first failure, roll back.
    Returns (acquired_list, failed_seat_or_None)."""
    r = get_redis()
    acquired: list[str] = []
    for seat in seat_numbers:
        if r.set(_key(trip_id, seat), reference, nx=True, ex=ttl):
            acquired.append(seat)
        else:
            release_holds(trip_id, acquired, reference)
            return acquired, seat
    return acquired, None


def release_holds(trip_id, seat_numbers: list[str], reference: str) -> None:
    """Release only holds we still own (value matches our reference)."""
    r = get_redis()
    for seat in seat_numbers:
        key = _key(trip_id, seat)
        if r.get(key) == reference:
            r.delete(key)

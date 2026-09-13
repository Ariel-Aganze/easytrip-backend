from __future__ import annotations

from datetime import date

from apps.trips.selectors import search_trips as base_search

CHEAPEST = "CHEAPEST"
FASTEST = "FASTEST"
HIGHEST_RATED = "HIGHEST_RATED"
RECOMMENDED = "RECOMMENDED"
SORT_MODES = {CHEAPEST, FASTEST, HIGHEST_RATED, RECOMMENDED}

_UNKNOWN = 10**9  # sentinel duration for trips with no known travel time


def _duration_minutes(trip) -> int:
    if trip.arrival_datetime:
        return int((trip.arrival_datetime - trip.departure_datetime).total_seconds() // 60)
    return trip.route.estimated_duration_minutes or _UNKNOWN


def _rating(trip) -> tuple[float, int]:
    rating = getattr(trip.operator, "rating", None)
    return (float(rating.average), rating.count) if rating else (0.0, 0)


def _normalize(value: float, low: float, high: float, invert: bool = False) -> float:
    score = 1.0 if high == low else (value - low) / (high - low)
    return (1 - score) if invert else score


def search(
    *, origin_id, destination_id, day: date, passengers: int = 1, sort: str = RECOMMENDED
) -> list[dict]:
    trips = list(
        base_search(
            origin_id=origin_id, destination_id=destination_id, day=day, passengers=passengers
        ).select_related("operator__rating")
    )
    if not trips:
        return []

    durations = [_duration_minutes(t) for t in trips]
    prices = [float(t.price) for t in trips]
    known = [d for d in durations if d < _UNKNOWN]
    min_price, max_price = min(prices), max(prices)
    min_dur, max_dur = (min(known), max(known)) if known else (0, 0)

    scored = []
    for trip, duration in zip(trips, durations, strict=True):
        avg, count = _rating(trip)
        price_score = _normalize(
            float(trip.price), min_price, max_price, invert=True
        )  # cheaper is better
        dur_score = (
            0.0 if duration >= _UNKNOWN else _normalize(duration, min_dur, max_dur, invert=True)
        )
        rating_score = avg / 5.0
        # Blended recommendation: mostly price, then speed and reputation.
        score = round(0.40 * price_score + 0.30 * dur_score + 0.30 * rating_score, 4)
        scored.append(
            {
                "trip": trip,
                "duration": duration,
                "rating_average": round(avg, 2),
                "rating_count": count,
                "score": score,
            }
        )

    if sort == CHEAPEST:
        scored.sort(key=lambda e: (e["trip"].price, e["trip"].departure_datetime))
    elif sort == FASTEST:
        scored.sort(key=lambda e: (e["duration"], e["trip"].price))
    elif sort == HIGHEST_RATED:
        scored.sort(key=lambda e: (-e["rating_average"], e["trip"].price))
    else:  # RECOMMENDED
        scored.sort(key=lambda e: -e["score"])

    return [_serialize(e) for e in scored]


def _serialize(entry: dict) -> dict:
    trip = entry["trip"]
    return {
        "id": str(trip.id),
        "operator_name": trip.operator.display_name,
        "origin": trip.route.origin.name,
        "destination": trip.route.destination.name,
        "departure_datetime": trip.departure_datetime.isoformat(),
        "arrival_datetime": trip.arrival_datetime.isoformat() if trip.arrival_datetime else None,
        "duration_minutes": None if entry["duration"] >= _UNKNOWN else entry["duration"],
        "price": str(trip.price),
        "currency": trip.currency.code,
        "seats_available": trip.seats_available,
        "vehicle_type": trip.vehicle.vehicle_type.name,
        "rating_average": entry["rating_average"],
        "rating_count": entry["rating_count"],
        "score": entry["score"],
    }

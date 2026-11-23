from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common.exceptions import ApplicationError
from apps.geo.currency import convert
from apps.geo.models import City, Country, ExchangeRate
from apps.operators import services as operator_services
from apps.payments import services as payments
from apps.payments.tests.test_money_flows import (  # noqa: F401
    _book,
    _clear_redis,
    operator,
    trip,
)

User = get_user_model()
pytestmark = pytest.mark.django_db
D = Decimal


def _rate(base, quote, rate, days_ago=0):
    return ExchangeRate.objects.create(
        base_id=base,
        quote_id=quote,
        rate=D(rate),
        effective_at=timezone.now() - timedelta(days=days_ago),
    )


# --- 3.10 currencies --------------------------------------------------------
def test_convert_uses_latest_rate_inverse_and_minor_units():
    assert convert(D("20"), "USD", "RWF") is None  # no rate yet
    _rate("USD", "RWF", "1300", days_ago=5)
    _rate("USD", "RWF", "1350.5", days_ago=1)
    assert convert(D("20.00"), "USD", "RWF") == (D("27010"), D("1350.50000000"))  # RWF: 0 dp
    amount, rate = convert(D("27010"), "RWF", "USD")  # via the inverse quote
    assert amount == D("20.00")
    assert convert(D("5"), "USD", "USD") == (D("5.00"), D("1.00000000"))


def test_future_rates_are_ignored():
    _rate("USD", "KES", "130", days_ago=-1)
    assert convert(D("1"), "USD", "KES") is None


def test_trip_detail_and_search_show_display_price(trip):  # noqa: F811
    _rate("USD", "RWF", "1300")
    client = APIClient()
    detail = client.get(f"/api/v1/trips/{trip.id}/?display_currency=rwf").data
    assert detail["price"] == "20.00" and detail["currency"] == "USD"  # what you pay
    assert detail["display"] == {"currency": "RWF", "price": "26000", "rate": "1300.00000000"}
    assert client.get(f"/api/v1/trips/{trip.id}/").data["display"] is None
    assert client.get(f"/api/v1/trips/{trip.id}/?display_currency=XXX").status_code == 400

    goma, kigali = City.objects.get(name="Goma"), City.objects.get(name="Kigali")
    rows = client.get(
        "/api/v1/search/trips/",
        {
            "origin": goma.id,
            "destination": kigali.id,
            "date": trip.departure_datetime.date().isoformat(),
            "display_currency": "RWF",
        },
    ).data["results"]
    assert rows[0]["display"]["price"] == "26000"


def test_booking_snapshots_displayed_amount(trip):  # noqa: F811
    _rate("USD", "RWF", "1300")
    customer = User.objects.create_user(
        phone_number="+250780000009", full_name="R", password="str0ngPass!"
    )
    client = APIClient()
    client.force_authenticate(user=customer)
    resp = client.post(
        "/api/v1/bookings/",
        {
            "trip": str(trip.id),
            "passengers": [{"full_name": "R", "seat_number": "1"}],
            "display_currency": "RWF",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert resp.data["ticket_total"] == "20.00" and resp.data["currency"] == "USD"
    assert resp.data["display_currency"] == "RWF"
    assert resp.data["display_total"] == "26000.00"
    _rate("USD", "RWF", "9999")  # later rate changes don't alter the booking
    assert client.get(f"/api/v1/bookings/{resp.data['id']}/").data["display_total"] == "26000.00"


def test_admin_manages_exchange_rates():
    admin = User.objects.create_user(
        phone_number="+243990009998", full_name="A", password="str0ngPass!", role="ADMIN"
    )
    client = APIClient()
    client.force_authenticate(user=admin)
    resp = client.post(
        "/api/v1/admin/exchange-rates/", {"base": "USD", "quote": "UGX", "rate": "3800"}
    )
    assert resp.status_code == 201, resp.data
    assert (
        client.post(
            "/api/v1/admin/exchange-rates/", {"base": "USD", "quote": "USD", "rate": "1"}
        ).status_code
        == 400
    )
    rows = client.get("/api/v1/admin/exchange-rates/?base=usd").data["results"]
    assert rows[0]["quote"] == "UGX"


# --- 3.11 per-country settings ----------------------------------------------
def test_seeded_networks_exposed():
    rw = APIClient().get("/api/v1/geo/countries/RW/").data
    assert rw["payment_networks"] == ["MTN_MOMO", "AIRTEL_MONEY"]


def test_trip_payment_options_cover_both_countries(trip):  # noqa: F811
    options = APIClient().get(f"/api/v1/trips/{trip.id}/").data["payment_options"]
    assert [o["country"] for o in options] == ["CD", "RW"]  # Goma -> Kigali


@pytest.mark.parametrize(
    "network, msisdn, ok",
    [
        ("MPESA", "+243990000001", True),  # DRC number, DRC network
        ("MTN_MOMO", "+250780000001", True),  # Rwandan traveller, Rwandan network
        ("MTN_MOMO", "+243990000001", False),  # MTN isn't offered in DRC
        ("MPESA", "+254700000001", False),  # Kenyan number on a Goma-Kigali trip
    ],
)
def test_payment_network_validated_against_trip_countries(trip, network, msisdn, ok):  # noqa: F811
    booking = _book(trip)
    if ok:
        assert payments.initiate_payment(booking=booking, network=network, msisdn=msisdn)
    else:
        with pytest.raises(ApplicationError, match="can't be used"):
            payments.initiate_payment(booking=booking, network=network, msisdn=msisdn)


def test_countries_without_config_accept_any_network(trip):  # noqa: F811
    Country.objects.update(payment_networks=[])
    booking = _book(trip)
    assert payments.initiate_payment(booking=booking, network="MTN_MOMO", msisdn="+1555")


def test_payout_account_must_match_operator_country(operator):  # noqa: F811
    with pytest.raises(ApplicationError, match="not available"):
        operator_services.add_payout_account(
            operator=operator,
            provider="MTN_MOMO",
            msisdn="+243990000011",
            account_name="x",
            currency=None,  # rejected before it's used
        )
    with pytest.raises(ApplicationError, match="number"):
        operator_services.add_payout_account(
            operator=operator,
            provider="AIRTEL_MONEY",
            msisdn="+250780000011",
            account_name="x",
            currency=None,  # rejected before it's used
        )

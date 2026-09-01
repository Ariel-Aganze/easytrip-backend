import pytest
from django.urls import reverse
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def test_countries_lists_seeded_active_markets(client):
    resp = client.get(reverse("geo:country-list"))
    assert resp.status_code == 200
    codes = {c["code"] for c in resp.data}
    assert {"CD", "RW", "UG", "KE"} <= codes


def test_country_carries_currency_and_calling_code(client):
    resp = client.get(reverse("geo:country-detail", args=["CD"]))
    assert resp.status_code == 200
    assert resp.data["default_currency"] == "CDF"
    assert resp.data["calling_code"] == "+243"


def test_cities_filter_by_country(client):
    resp = client.get(reverse("geo:city-list"), {"country": "CD"})
    assert resp.status_code == 200
    results = resp.data["results"]
    assert all(c["country"] == "CD" for c in results)
    assert any(c["name"] == "Goma" for c in results)


def test_geo_is_public(client):
    # No auth header, still 200 (reference data is public).
    assert client.get(reverse("geo:currency-list")).status_code == 200

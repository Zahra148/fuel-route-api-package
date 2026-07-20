import pytest
import requests
import responses
from django.core.cache import cache

from routing.exceptions import GeocodingError
from routing.services import geocoding


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@responses.activate
def test_geocode_success():
    responses.add(
        responses.GET,
        "https://nominatim.openstreetmap.org/search",
        json=[{"display_name": "Chicago, Cook County, Illinois, USA", "lat": "41.8781", "lon": "-87.6298"}],
        status=200,
    )
    result = geocoding.geocode("Chicago, IL")
    assert result.lat == pytest.approx(41.8781)
    assert result.lng == pytest.approx(-87.6298)
    assert "Chicago" in result.display_name


@responses.activate
def test_geocode_no_results_raises():
    responses.add(
        responses.GET, "https://nominatim.openstreetmap.org/search", json=[], status=200,
    )
    with pytest.raises(GeocodingError):
        geocoding.geocode("Nowhereville, ZZ")


@responses.activate
def test_geocode_network_failure_raises():
    responses.add(
        responses.GET, "https://nominatim.openstreetmap.org/search", body=requests.exceptions.ConnectionError("boom"),
    )
    with pytest.raises(GeocodingError):
        geocoding.geocode("Chicago, IL")


@responses.activate
def test_geocode_result_is_cached_and_skips_second_http_call():
    responses.add(
        responses.GET,
        "https://nominatim.openstreetmap.org/search",
        json=[{"display_name": "Chicago, Illinois, USA", "lat": "41.8781", "lon": "-87.6298"}],
        status=200,
    )
    geocoding.geocode("Chicago, IL")
    geocoding.geocode("  chicago,   il  ")  # same location, different whitespace/case
    assert len(responses.calls) == 1

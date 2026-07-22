import pytest
import requests
import responses
from django.core.cache import cache

from routing.exceptions import GeocodingError
from routing.services import geocoding

PHOTON_URL = "https://photon.komoot.io/api/"


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


def _photon_feature(name="Chicago", state="Illinois", country="United States",
                     countrycode="US", lon=-87.6298, lat=41.8781):
    return {
        "type": "Feature",
        "properties": {"name": name, "state": state, "country": country, "countrycode": countrycode},
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
    }


@responses.activate
def test_geocode_success():
    responses.add(
        responses.GET, PHOTON_URL,
        json={"type": "FeatureCollection", "features": [_photon_feature()]},
        status=200,
    )
    result = geocoding.geocode("Chicago, IL")
    assert result.lat == pytest.approx(41.8781)
    assert result.lng == pytest.approx(-87.6298)
    assert "Chicago" in result.display_name


@responses.activate
def test_geocode_prefers_us_result_over_non_us():
    responses.add(
        responses.GET, PHOTON_URL,
        json={"type": "FeatureCollection", "features": [
            _photon_feature(name="Paris", country="France", countrycode="FR", lon=2.35, lat=48.85),
            _photon_feature(name="Paris", state="Texas", countrycode="US", lon=-95.55, lat=33.66),
        ]},
        status=200,
    )
    result = geocoding.geocode("Paris")
    assert result.lat == pytest.approx(33.66)  # the US one, not the French one


@responses.activate
def test_geocode_no_results_raises():
    responses.add(
        responses.GET, PHOTON_URL,
        json={"type": "FeatureCollection", "features": []},
        status=200,
    )
    with pytest.raises(GeocodingError):
        geocoding.geocode("Nowhereville, ZZ")


@responses.activate
def test_geocode_network_failure_raises():
    responses.add(
        responses.GET, PHOTON_URL, body=requests.exceptions.ConnectionError("boom"),
    )
    with pytest.raises(GeocodingError):
        geocoding.geocode("Chicago, IL")


@responses.activate
def test_geocode_result_is_cached_and_skips_second_http_call():
    responses.add(
        responses.GET, PHOTON_URL,
        json={"type": "FeatureCollection", "features": [_photon_feature()]},
        status=200,
    )
    geocoding.geocode("Chicago, IL")
    geocoding.geocode("  chicago,   il  ")  # same location, different whitespace/case
    assert len(responses.calls) == 1

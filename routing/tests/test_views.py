import pytest
import responses
from django.core.cache import cache
from rest_framework.test import APIClient

from routing.models import FuelStation


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


def _mock_geocode(query, lat, lon, display_name=None):
    responses.add(
        responses.GET,
        "https://photon.komoot.io/api/",
        json={"type": "FeatureCollection", "features": [{
            "type": "Feature",
            "properties": {"name": display_name or query, "state": "", "country": "United States", "countrycode": "US"},
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
        }]},
        status=200,
    )


def _mock_route(start_lat, start_lng, end_lat, end_lng, distance_miles, coords):
    meters = distance_miles * 1609.344
    responses.add(
        responses.GET,
        f"https://router.project-osrm.org/route/v1/driving/{start_lng},{start_lat};{end_lng},{end_lat}",
        json={
            "code": "Ok",
            "routes": [{
                "distance": meters,
                "duration": 3600,
                "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in coords]},
            }],
        },
        status=200,
    )


@pytest.mark.django_db
@responses.activate
def test_route_plan_end_to_end_with_text_addresses():
    FuelStation.objects.create(
        opis_id=1, name="Cheap Gas", address="", city="Midway", state="IL",
        price_per_gallon="2.50", latitude=40.0, longitude=-88.0,
    )

    _mock_geocode("Chicago, IL", 40.0, -90.0)
    _mock_geocode("Indianapolis, IN", 40.0, -85.0)
    route_coords = [(40.0, -90.0 + i * 0.05) for i in range(101)]
    _mock_route(40.0, -90.0, 40.0, -85.0, distance_miles=257.4, coords=route_coords)

    client = APIClient()
    resp = client.post("/api/route/plan/", {"start": "Chicago, IL", "finish": "Indianapolis, IN"}, format="json")

    assert resp.status_code == 200
    body = resp.json()
    assert body["distance_miles"] == pytest.approx(257.4)
    assert body["external_api_calls"] == {"geocoding": 2, "directions": 1}
    assert body["fuel_plan"]["feasible"] is True
    # trip is under 500mi range -> no stop required
    assert body["fuel_plan"]["stops"] == []


@pytest.mark.django_db
@responses.activate
def test_route_plan_with_raw_coordinates_skips_geocoding():
    route_coords = [(40.0, -90.0 + i * 0.05) for i in range(101)]
    _mock_route(40.0, -90.0, 40.0, -85.0, distance_miles=257.4, coords=route_coords)

    client = APIClient()
    resp = client.post("/api/route/plan/", {
        "start_lat": 40.0, "start_lng": -90.0,
        "finish_lat": 40.0, "finish_lng": -85.0,
    }, format="json")

    assert resp.status_code == 200
    body = resp.json()
    assert body["external_api_calls"] == {"geocoding": 0, "directions": 1}


@pytest.mark.django_db
def test_route_plan_requires_start_and_finish():
    client = APIClient()
    resp = client.post("/api/route/plan/", {"start": "Chicago, IL"}, format="json")
    assert resp.status_code == 400
    assert "finish" in resp.json()


@pytest.mark.django_db
@responses.activate
def test_route_plan_multi_stop_long_trip():
    # Two cheap stations spaced so a 900mi trip needs exactly two stops.
    FuelStation.objects.create(
        opis_id=1, name="Stop A", address="", city="A", state="IL",
        price_per_gallon="3.00", latitude=40.0, longitude=-93.0,
    )
    FuelStation.objects.create(
        opis_id=2, name="Stop B", address="", city="B", state="NE",
        price_per_gallon="2.80", latitude=40.0, longitude=-99.0,
    )

    _mock_geocode("PointX", 40.0, -90.0)
    _mock_geocode("PointY", 40.0, -105.0)
    route_coords = [(40.0, -90.0 - i * 0.15) for i in range(101)]  # heads west
    _mock_route(40.0, -90.0, 40.0, -105.0, distance_miles=900.0, coords=route_coords)

    client = APIClient()
    resp = client.post("/api/route/plan/", {
        "start": "PointX", "finish": "PointY",
        "vehicle_range_miles": 500, "mpg": 10,
    }, format="json")

    assert resp.status_code == 200
    body = resp.json()
    assert body["fuel_plan"]["feasible"] is True
    assert len(body["fuel_plan"]["stops"]) >= 1
    assert body["fuel_plan"]["total_fuel_cost_usd"] > 0


@pytest.mark.django_db
def test_map_view_empty_state():
    client = APIClient()
    resp = client.get("/map/")
    assert resp.status_code == 200
    assert b"Enter a start and finish location" in resp.content


@pytest.mark.django_db
def test_map_view_missing_one_field_shows_error():
    client = APIClient()
    resp = client.get("/map/", {"start": "Chicago, IL"})
    assert resp.status_code == 200
    assert b"Please provide both" in resp.content


@pytest.mark.django_db
@responses.activate
def test_map_view_renders_route_on_success():
    FuelStation.objects.create(
        opis_id=1, name="Test Fuel Stop", address="", city="Midway", state="IL",
        price_per_gallon="2.50", latitude=40.0, longitude=-88.0,
    )
    _mock_geocode("Chicago, IL", 40.0, -90.0)
    _mock_geocode("Indianapolis, IN", 40.0, -85.0)
    route_coords = [(40.0, -90.0 + i * 0.05) for i in range(101)]
    _mock_route(40.0, -90.0, 40.0, -85.0, distance_miles=257.4, coords=route_coords)

    client = APIClient()
    resp = client.get("/map/", {"start": "Chicago, IL", "finish": "Indianapolis, IN"})
    assert resp.status_code == 200
    assert b"L.geoJSON" in resp.content
    assert b"Enter a start" not in resp.content
    # trip is under 500mi range -> no stop needed, table should show the empty-state message
    assert b"no refueling stop is required" in resp.content


@pytest.mark.django_db
@responses.activate
def test_map_view_results_table_shows_real_station_data_for_long_trip():
    FuelStation.objects.create(
        opis_id=1, name="Cheap Gas Stop", address="", city="Midway", state="IL",
        price_per_gallon="2.50", latitude=40.0, longitude=-93.0,
    )
    _mock_geocode("PointX", 40.0, -90.0)
    _mock_geocode("PointY", 40.0, -100.0)
    route_coords = [(40.0, -90.0 - i * 0.1) for i in range(101)]  # heads west, ~600mi
    _mock_route(40.0, -90.0, 40.0, -100.0, distance_miles=600.0, coords=route_coords)

    client = APIClient()
    resp = client.get("/map/", {"start": "PointX", "finish": "PointY"})
    assert resp.status_code == 200
    body = resp.content.decode()
    # the station's real name/city must appear in the rendered HTML table
    assert "Cheap Gas Stop" in body
    assert "Midway, IL" in body
    # and the JS pin data must use the correct nested "station" key, not a flat one
    assert "s.station.lat" in body
    assert "s.station.name" in body

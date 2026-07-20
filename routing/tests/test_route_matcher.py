import pytest

from routing.models import FuelStation
from routing.services.route_matcher import match_stations_to_route


@pytest.mark.django_db
def test_matches_stations_within_corridor_and_computes_mile_markers():
    # A perfectly straight route along the same latitude, ~1 mile per 0.0145deg lon.
    # Build a simple route from (40.0, -90.0) to (40.0, -85.0) -> ~257 miles east.
    route = [(40.0, -90.0 + i * 0.05) for i in range(101)]  # 101 points, 5 deg span

    FuelStation.objects.create(
        opis_id=1, name="On Route", address="", city="Testville", state="IL",
        price_per_gallon="3.00", latitude=40.001, longitude=-88.0,  # ~0.07mi off route
    )
    FuelStation.objects.create(
        opis_id=2, name="Far Away", address="", city="Nowhere", state="IL",
        price_per_gallon="2.50", latitude=45.0, longitude=-88.0,  # way off route
    )

    matched = match_stations_to_route(route, FuelStation.objects.all(), corridor_miles=10)

    names = [m["name"] for m in matched]
    assert "On Route" in names
    assert "Far Away" not in names

    on_route = next(m for m in matched if m["name"] == "On Route")
    # Roughly the fraction of the route's longitude span it's at (2/5 of the way -> ~103mi of ~257mi)
    assert 50 < on_route["mile"] < 150


@pytest.mark.django_db
def test_empty_route_returns_no_matches():
    assert match_stations_to_route([], FuelStation.objects.all()) == []
    assert match_stations_to_route([(40.0, -90.0)], FuelStation.objects.all()) == []


@pytest.mark.django_db
def test_bounding_box_prefilter_excludes_distant_states():
    route = [(34.0, -118.0), (34.0, -117.0)]  # short LA-area route
    FuelStation.objects.create(
        opis_id=3, name="NYC Station", address="", city="New York", state="NY",
        price_per_gallon="3.50", latitude=40.7128, longitude=-74.0060,
    )
    matched = match_stations_to_route(route, FuelStation.objects.all(), corridor_miles=10)
    assert matched == []

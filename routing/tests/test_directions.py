import pytest
import requests
import responses

from routing.exceptions import DirectionsError
from routing.services import directions


@responses.activate
def test_get_driving_route_success():
    responses.add(
        responses.GET,
        "https://router.project-osrm.org/route/v1/driving/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [{
                "distance": 1600934.4,  # meters -> exactly 994.72 miles
                "duration": 36000,      # seconds -> 10 hours
                "geometry": {"type": "LineString", "coordinates": [[-87.6298, 41.8781], [-104.9903, 39.7392]]},
            }],
        },
        status=200,
    )
    result = directions.get_driving_route(41.8781, -87.6298, 39.7392, -104.9903)
    assert result.distance_miles == pytest.approx(994.72, rel=1e-3)
    assert result.duration_hours == pytest.approx(10.0)
    assert result.coordinates[0] == pytest.approx((41.8781, -87.6298))
    assert result.coordinates[-1] == pytest.approx((39.7392, -104.9903))


@responses.activate
def test_get_driving_route_no_route_raises():
    responses.add(
        responses.GET,
        "https://router.project-osrm.org/route/v1/driving/0,0;1,1",
        json={"code": "NoRoute", "routes": []},
        status=200,
    )
    with pytest.raises(DirectionsError):
        directions.get_driving_route(0, 0, 1, 1)


@responses.activate
def test_get_driving_route_network_failure_raises():
    responses.add(
        responses.GET,
        "https://router.project-osrm.org/route/v1/driving/0,0;1,1",
        body=requests.exceptions.ConnectionError("boom"),
    )
    with pytest.raises(DirectionsError):
        directions.get_driving_route(0, 0, 1, 1)

"""
Directions: get a driving route (geometry + distance + duration) between two
coordinates.

Uses the OSRM public demo server -- free, no API key required. This is the
one call per request that matters most for the "don't hammer the map API"
requirement: a single fresh route request makes exactly one call here.
"""
import logging

import requests
from django.conf import settings

from routing.exceptions import DirectionsError

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344


class DirectionsResult:
    def __init__(self, distance_miles, duration_hours, coordinates):
        self.distance_miles = distance_miles
        self.duration_hours = duration_hours
        # list of (lat, lng) tuples, in travel order
        self.coordinates = coordinates


def get_driving_route(start_lat, start_lng, end_lat, end_lng, *, session=None):
    """
    Fetch a single driving route from OSRM between two points.
    Raises DirectionsError on failure or if no route exists.
    """
    coords_path = f"{start_lng},{start_lat};{end_lng},{end_lat}"
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords_path}"
    params = {"overview": "full", "geometries": "geojson"}
    headers = {"User-Agent": settings.MAP_HTTP_USER_AGENT}

    http = session or requests
    try:
        resp = http.get(url, params=params, headers=headers, timeout=settings.MAP_HTTP_TIMEOUT_SECONDS)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        logger.warning("Directions request failed: %s", exc)
        raise DirectionsError("Could not reach the routing service.") from exc

    if data.get("code") != "Ok" or not data.get("routes"):
        raise DirectionsError(
            "No drivable route could be found between those two locations. "
            f"({data.get('code', 'unknown error')})"
        )

    route = data["routes"][0]
    distance_miles = route["distance"] / METERS_PER_MILE
    duration_hours = route["duration"] / 3600.0
    # GeoJSON coordinates are [lon, lat]; flip to (lat, lon) for the rest of the app.
    coordinates = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]

    return DirectionsResult(distance_miles=distance_miles, duration_hours=duration_hours, coordinates=coordinates)

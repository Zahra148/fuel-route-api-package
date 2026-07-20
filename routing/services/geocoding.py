"""
Geocoding: turn a free-text location ("Los Angeles, CA") into coordinates.

Uses OpenStreetMap's Nominatim search API -- free, no API key required. Per
Nominatim's usage policy we send a descriptive User-Agent and cache results
so the same address is never looked up twice.
"""
import hashlib
import logging

import requests
from django.conf import settings
from django.core.cache import cache

from routing.exceptions import GeocodingError

logger = logging.getLogger(__name__)


class GeocodeResult:
    def __init__(self, query, display_name, lat, lng):
        self.query = query
        self.display_name = display_name
        self.lat = lat
        self.lng = lng

    def as_dict(self):
        return {"query": self.query, "display_name": self.display_name, "lat": self.lat, "lng": self.lng}


def geocode(location_text, *, country_codes="us", session=None):
    """
    Resolve free-text `location_text` to a GeocodeResult.
    Raises GeocodingError if the location can't be resolved.

    Results are cached (by normalized query text) so repeat requests for the
    same address make zero external calls.
    """
    normalized = " ".join(location_text.strip().split()).lower()
    digest = hashlib.sha256(f"{country_codes}:{normalized}".encode()).hexdigest()
    cache_key = f"geocode:{digest}"
    cached = cache.get(cache_key)
    if cached is not None:
        return GeocodeResult(**cached)

    params = {
        "q": location_text,
        "format": "jsonv2",
        "limit": 1,
    }
    if country_codes:
        params["countrycodes"] = country_codes

    headers = {"User-Agent": settings.MAP_HTTP_USER_AGENT}

    http = session or requests
    try:
        resp = http.get(
            f"{settings.NOMINATIM_BASE_URL}/search",
            params=params,
            headers=headers,
            timeout=settings.MAP_HTTP_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        logger.warning("Geocoding request failed for %r: %s", location_text, exc)
        raise GeocodingError(f"Could not reach geocoding service to resolve '{location_text}'.") from exc

    if not data:
        raise GeocodingError(
            f"Could not find a location matching '{location_text}'. "
            "Try a more specific address, or 'City, State'."
        )

    match = data[0]
    result = GeocodeResult(
        query=location_text,
        display_name=match.get("display_name", location_text),
        lat=float(match["lat"]),
        lng=float(match["lon"]),
    )
    cache.set(cache_key, result.as_dict(), settings.GEOCODE_CACHE_TTL_SECONDS)
    return result

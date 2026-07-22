"""
Geocoding: turn a free-text location ("Los Angeles, CA") into coordinates.

Uses Photon (https://photon.komoot.io) -- a free, no-API-key geocoder built
on OpenStreetMap data, run by Komoot. Chosen as an alternative to Nominatim
after Nominatim's public server started rejecting requests from some
networks/regions. Results are cached so the same address is never looked up
twice.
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


def _display_name(properties):
    parts = [properties.get("name"), properties.get("state"), properties.get("country")]
    return ", ".join(p for p in parts if p)


def geocode(location_text, *, country_code="us", session=None):
    """
    Resolve free-text `location_text` to a GeocodeResult.
    Raises GeocodingError if the location can't be resolved.

    Results are cached (by normalized query text) so repeat requests for the
    same address make zero external calls.
    """
    normalized = " ".join(location_text.strip().split()).lower()
    digest = hashlib.sha256(f"{country_code}:{normalized}".encode()).hexdigest()
    cache_key = f"geocode:{digest}"
    cached = cache.get(cache_key)
    if cached is not None:
        return GeocodeResult(**cached)

    # Ask for a few results, not just 1, so we can filter to a US match --
    # Photon is a global geocoder (unlike Nominatim's countrycodes param,
    # it has no reliable server-side country filter for the free endpoint).
    params = {"q": location_text, "limit": 5}
    headers = {"User-Agent": settings.MAP_HTTP_USER_AGENT}

    http = session or requests
    try:
        resp = http.get(
            settings.PHOTON_BASE_URL,
            params=params,
            headers=headers,
            timeout=settings.MAP_HTTP_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        logger.warning("Geocoding request failed for %r: %s", location_text, exc)
        raise GeocodingError(f"Could not reach geocoding service to resolve '{location_text}'.") from exc

    features = data.get("features", [])
    if country_code:
        us_features = [f for f in features if f.get("properties", {}).get("countrycode", "").lower() == country_code]
        features = us_features or features  # fall back to any match rather than erroring outright

    if not features:
        raise GeocodingError(
            f"Could not find a location matching '{location_text}'. "
            "Try a more specific address, or 'City, State'."
        )

    match = features[0]
    lon, lat = match["geometry"]["coordinates"]
    result = GeocodeResult(
        query=location_text,
        display_name=_display_name(match.get("properties", {})) or location_text,
        lat=float(lat),
        lng=float(lon),
    )
    cache.set(cache_key, result.as_dict(), settings.GEOCODE_CACHE_TTL_SECONDS)
    return result

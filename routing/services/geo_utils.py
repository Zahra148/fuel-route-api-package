"""Small geo math helpers shared by the geocoding, routing, and matching services."""
import math

import numpy as np

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in miles between two (lat, lon) points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def haversine_miles_vectorized(lat1, lon1, lats2, lons2):
    """
    Vectorized great-circle distance (miles) from a single point (lat1, lon1)
    to an array of points (lats2, lons2). Used to find, for many candidate
    fuel stations at once, their distance to every point on a route.
    """
    lat1r = math.radians(lat1)
    lon1r = math.radians(lon1)
    lats2r = np.radians(lats2)
    lons2r = np.radians(lons2)

    dphi = lats2r - lat1r
    dlambda = lons2r - lon1r
    a = np.sin(dphi / 2) ** 2 + math.cos(lat1r) * np.cos(lats2r) * np.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(np.clip(a, 0, 1)))

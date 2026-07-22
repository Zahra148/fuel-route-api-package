"""
Django settings for the Fuel Route API project.

Configuration is environment-driven (see .env.example) so the same codebase
runs unmodified in local dev, CI, and production.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# --------------------------------------------------------------------------
# Core / security
# --------------------------------------------------------------------------
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-dev-only-key-change-me-in-production",
)
DEBUG = env_bool("DJANGO_DEBUG", True)

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",") if h.strip()]

# --------------------------------------------------------------------------
# Applications
# --------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "routing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "routing" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
# SQLite by default (zero setup, perfect for this assessment). Set DATABASE_URL
# to point at Postgres/MySQL/etc. in production if you prefer.
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    import dj_database_url  # optional dependency, only needed if DATABASE_URL is set
    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=600)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# --------------------------------------------------------------------------
# Password validation (kept default; admin/auth aren't the focus of this API)
# --------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --------------------------------------------------------------------------
# I18N
# --------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --------------------------------------------------------------------------
# Static files
# --------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Caching
# --------------------------------------------------------------------------
# Used to cache geocoding results (and, optionally, full route responses) so
# repeated requests for the same locations don't re-hit the external map API.
# Swap LOCATION for a Redis/Memcached backend in production.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "fuel-route-api-cache",
    }
}
GEOCODE_CACHE_TTL_SECONDS = int(os.environ.get("GEOCODE_CACHE_TTL_SECONDS", 60 * 60 * 24 * 30))  # 30 days
ROUTE_CACHE_TTL_SECONDS = int(os.environ.get("ROUTE_CACHE_TTL_SECONDS", 60 * 60))  # 1 hour

# --------------------------------------------------------------------------
# Django REST Framework
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": (
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ),
    "DEFAULT_THROTTLE_CLASSES": [],
    "EXCEPTION_HANDLER": "routing.exceptions.api_exception_handler",
}

# --------------------------------------------------------------------------
# Map / routing provider configuration
# --------------------------------------------------------------------------
# Free, keyless providers by default, so the project runs with zero signup:
#   - Geocoding: OpenStreetMap Nominatim (https://nominatim.org/release-docs/latest/api/Search/)
#   - Directions: OSRM public demo server (https://project-osrm.org/docs/v5.24.0/api/)
# These are rate-limited "fair use" public instances -- fine for this assessment/demo.
# For production, self-host OSRM/Nominatim or switch to a commercial provider
# (e.g. OpenRouteService, Mapbox, Google) by changing the URLs/adapter below.
NOMINATIM_BASE_URL = os.environ.get("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org")
PHOTON_BASE_URL = os.environ.get("PHOTON_BASE_URL", "https://photon.komoot.io/api/")
OSRM_BASE_URL = os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org")
MAP_HTTP_USER_AGENT = os.environ.get(
    "MAP_HTTP_USER_AGENT", "fuel-route-api-assessment (contact: set MAP_HTTP_CONTACT_EMAIL in .env)"
)
MAP_HTTP_TIMEOUT_SECONDS = float(os.environ.get("MAP_HTTP_TIMEOUT_SECONDS", 10))

# --------------------------------------------------------------------------
# Fuel-planning defaults
# --------------------------------------------------------------------------
DEFAULT_VEHICLE_RANGE_MILES = float(os.environ.get("DEFAULT_VEHICLE_RANGE_MILES", 500))
DEFAULT_VEHICLE_MPG = float(os.environ.get("DEFAULT_VEHICLE_MPG", 10))
# How far (miles) off the route a fuel station may be and still be considered
# "on the way". Station coordinates are city-centroid precision (see README),
# so this is intentionally generous rather than a tight highway corridor.
FUEL_STATION_CORRIDOR_MILES = float(os.environ.get("FUEL_STATION_CORRIDOR_MILES", 12))
# Route geometry is downsampled to this many points before nearest-station
# matching, to keep the request fast regardless of trip length.
ROUTE_SIMPLIFY_MAX_POINTS = int(os.environ.get("ROUTE_SIMPLIFY_MAX_POINTS", 1500))

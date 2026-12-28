"""Settings. The app stores nothing, so there is no database, session or admin."""

import os
from pathlib import Path

from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
# Nothing is signed (no sessions, cookies or tokens), so a per-process key is safe.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or get_random_secret_key()
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,.vercel.app").split(",")

INSTALLED_APPS = ["rest_framework", "planner"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {}
USE_TZ = True
TIME_ZONE = "UTC"
APPEND_SLASH = False

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"plan": "12/min", "geocode": "90/min"},
    # Behind one proxy, use the address it saw and not one the client sent.
    "NUM_PROXIES": int(os.environ.get("NUM_PROXIES", "1")),
    "EXCEPTION_HANDLER": "planner.views.exception_handler",
}

# Without a key the app still works, on the slower public Valhalla server.
ORS_API_KEY = os.environ.get("ORS_API_KEY", "")
ORS_URL = os.environ.get("ORS_URL", "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/json")
ROUTING_URL = os.environ.get("ROUTING_URL", "https://valhalla1.openstreetmap.de/route")
LONG_ROUTE_URL = os.environ.get("LONG_ROUTE_URL", "https://router.project-osrm.org/route/v1/driving")
WEATHER_URL = os.environ.get("WEATHER_URL", "https://api.open-meteo.com/v1/forecast")
GEOCODING_URL = os.environ.get("GEOCODING_URL", "https://photon.komoot.io/api/")
USER_AGENT = os.environ.get("USER_AGENT", "truck-weather-routing/1.0")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"planner": {"handlers": ["console"], "level": "INFO"}},
}

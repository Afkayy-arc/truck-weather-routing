"""Place search for the origin and destination boxes."""

from django.conf import settings
from django.core.cache import cache

from .upstream import UpstreamError, fetch

COUNTRIES = {"US", "CA"}
NORTH_AMERICA = "-168,24,-52,72"  # west, south, east, north
CACHE_SECONDS = 24 * 3600


def search(text: str) -> list[dict]:
    key = "geocode:" + text.lower().encode().hex()
    places = cache.get(key)
    if places is None:
        query = {"q": text, "limit": 12, "lang": "en", "bbox": NORTH_AMERICA}
        response = fetch("place search", "GET", settings.GEOCODING_URL, params=query)
        if response.status_code != 200:
            raise UpstreamError("Place search failed. Try a different spelling.")
        places = _places(response.json()["features"])
        cache.set(key, places, CACHE_SECONDS)
    return places


def _places(features: list[dict]) -> list[dict]:
    places = {}
    for feature in features:
        info = feature["properties"]
        if info.get("countrycode") not in COUNTRIES:
            continue
        street = " ".join(filter(None, (info.get("housenumber"), info.get("street"))))
        parts = [info.get("name") or street, info.get("city"), info.get("state")]
        label = ", ".join(dict.fromkeys(part for part in parts if part))
        lon, lat = feature["geometry"]["coordinates"]
        places.setdefault(label, {"label": label, "lat": lat, "lon": lon})
    return list(places.values())[:6]

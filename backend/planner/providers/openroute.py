"""Truck routes from OpenRouteService, the main provider."""

import logging

from django.conf import settings

from ..geo import Point, Track, decode_polyline, haversine
from ..upstream import UpstreamError, fetch
from ..vehicle import HEIGHT_M, LENGTH_M, WIDTH_M, NoRouteError, gross_kg

log = logging.getLogger(__name__)
NO_ROUTE = {2009, 2010}  # no connection between the points, or no road near one of them
SNAP_M = 5_000
DETOUR_SNAP_M = 25_000  # a detour point is only a rough area to drive through


def routes(stops: list[Point], load_lb: float, alternates: int = 0) -> list[Track]:
    """One route. The service has no alternatives above 100 km, so `alternates` is not used."""
    truck = {"height": HEIGHT_M, "width": WIDTH_M, "length": LENGTH_M, "weight": round(gross_kg(load_lb) / 1000, 2)}
    body = {
        "coordinates": [[lon, lat] for lat, lon in stops],
        "radiuses": [SNAP_M, *[DETOUR_SNAP_M] * (len(stops) - 2), SNAP_M],
        "options": {"vehicle_type": "hgv", "profile_params": {"restrictions": truck}},
        "units": "mi",
    }
    headers = {"Authorization": settings.ORS_API_KEY}
    response = fetch("routing", "POST", settings.ORS_URL, json=body, headers=headers)
    if response.status_code != 200:
        code = _error_code(response)
        log.warning("OpenRouteService returned %s, code %s", response.status_code, code)
        if code in NO_ROUTE:
            raise NoRouteError("No truck route was found between these places.")
        raise UpstreamError("The routing service refused the request. Try again shortly.")
    return [_track(route) for route in response.json()["routes"]]


def _error_code(response) -> int | None:
    try:
        return response.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return None


def _track(route: dict) -> Track:
    """Spread each step's own miles and time over its part of the line."""
    points = decode_polyline(route["geometry"], 5)
    miles, seconds = [0.0], [0.0]
    for segment in route["segments"]:
        for step in segment["steps"]:
            start, end = step["way_points"]
            part = points[start : end + 1]
            gaps = [haversine(a, b) for a, b in zip(part, part[1:])]
            total = sum(gaps)
            for gap in gaps:
                share = gap / total if total else 1 / len(gaps)
                miles.append(miles[-1] + step["distance"] * share)
                seconds.append(seconds[-1] + step["duration"] * share)
    if len(points) < 2 or not miles[-1]:
        raise NoRouteError("The origin and destination are the same place.")
    return Track(points, miles, seconds)

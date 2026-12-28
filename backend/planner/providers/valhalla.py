"""Truck routes from the public Valhalla server. Needs no key, but only allows gentle use."""

import logging
import threading
import time

from django.conf import settings

from ..geo import Point, Track, bearing, decode_polyline, haversine
from ..upstream import UpstreamError, fetch
from ..vehicle import HEIGHT_M, LENGTH_M, WIDTH_M, NoRouteError, gross_kg

log = logging.getLogger(__name__)
MAX_REQUEST_MI = 900  # the server refuses more than 1,500 km in one request
LEG_MI = 700
SPACING_SECONDS = 1.1  # its usage policy is about one request a second

_turn = threading.Lock()
_last_request = 0.0


def _check(response) -> None:
    """Only 400 means there is no route. Anything else, such as 403, is the service refusing us."""
    if response.status_code == 400:
        raise NoRouteError("No truck route was found between these places.")
    if response.status_code != 200:
        log.warning("Routing returned %s", response.status_code)
        raise UpstreamError("The routing service refused the request. Try again shortly.")


def _wait_for_turn() -> None:
    global _last_request
    with _turn:
        time.sleep(max(0.0, _last_request + SPACING_SECONDS - time.monotonic()))
        _last_request = time.monotonic()


def routes(stops: list[Point], load_lb: float, alternates: int = 0) -> list[Track]:
    if sum(haversine(a, b) for a, b in zip(stops, stops[1:])) > MAX_REQUEST_MI:
        return [_long_route(stops, load_lb)]
    locations = [{"lat": lat, "lon": lon} for lat, lon in stops]
    for via in locations[1:-1]:
        via.update(type="through", search_filter={"min_road_class": "primary"})
    return _valhalla(locations, load_lb, alternates)


def _long_route(stops: list[Point], load_lb: float) -> Track:
    """Join truck routes of about 600 miles each, split along a line from OSRM.

    OSRM has no length limit but only knows cars, so it just picks where to split. Every mile
    driven still comes from the truck router. The heading keeps each split on the correct
    side of a divided highway.
    """
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in stops)
    query = {"overview": "simplified", "geometries": "polyline6", "continue_straight": "true"}
    response = fetch("routing", "GET", f"{settings.LONG_ROUTE_URL}/{path}", params=query)
    _check(response)
    line = decode_polyline(response.json()["routes"][0]["geometry"])
    miles = [0.0]
    for a, b in zip(line, line[1:]):
        miles.append(miles[-1] + haversine(a, b))
    guide = Track(line, miles, miles)
    legs = max(round(guide.length / LEG_MI), 2)

    locations = [{"lat": stops[0][0], "lon": stops[0][1]}]
    for i in range(1, legs):
        mile = guide.length * i / legs
        (lat, lon), _ = guide.at(mile)
        heading = round(bearing((lat, lon), guide.at(mile + 1)[0])) % 360
        road = {"min_road_class": "primary"}
        locations.append({"lat": lat, "lon": lon, "heading": heading, "search_filter": road})
    locations.append({"lat": stops[-1][0], "lon": stops[-1][1]})
    parts = [_valhalla(list(pair), load_lb)[0] for pair in zip(locations, locations[1:])]
    return _join(parts)


def _join(parts: list[Track]) -> Track:
    points, miles, seconds, roads = [], [], [], {}
    for part in parts:
        start_mile, start_second = (miles[-1], seconds[-1]) if miles else (0.0, 0.0)
        points += part.points
        miles += [start_mile + m for m in part.miles]
        seconds += [start_second + s for s in part.seconds]
        for road, length in part.roads.items():
            roads[road] = roads.get(road, 0) + length
    return Track(points, miles, seconds)


def _valhalla(locations: list[dict], load_lb: float, alternates: int = 0) -> list[Track]:
    truck = {
        "weight": round(gross_kg(load_lb) / 1000, 2),
        "height": HEIGHT_M,
        "width": WIDTH_M,
        "length": LENGTH_M,
    }
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": truck},
        "alternates": alternates,
        "units": "miles",
    }
    _wait_for_turn()
    response = fetch("routing", "POST", settings.ROUTING_URL, json=body)
    _check(response)
    data = response.json()
    return [_track(t) for t in [data["trip"], *(a["trip"] for a in data.get("alternates", []))]]


def _track(trip: dict) -> Track:
    """Join the legs, spreading each manoeuvre's own time and length over its part of the line.

    Using manoeuvre times, not one average speed, keeps ETAs right when a trip mixes
    slow city streets with interstates.
    """
    points: list[Point] = []
    miles, seconds = [0.0], [0.0]
    for leg in trip["legs"]:
        shape = decode_polyline(leg["shape"])
        if not points:
            points.append(shape[0])
        for step in leg["maneuvers"]:
            part = shape[step["begin_shape_index"] : step["end_shape_index"] + 1]
            gaps = [haversine(a, b) for a, b in zip(part, part[1:])]
            total = sum(gaps)
            if not total:
                continue
            for point, gap in zip(part[1:], gaps):
                points.append(point)
                miles.append(miles[-1] + step["length"] * gap / total)
                seconds.append(seconds[-1] + step["time"] * gap / total)
    if len(points) < 2:
        raise NoRouteError("The origin and destination are the same place.")
    return Track(points, miles, seconds)

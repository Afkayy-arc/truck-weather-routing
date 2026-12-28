"""Finds three different truck routes, whichever provider is in use."""

import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from .geo import Point, Track, bearing, destination, haversine
from .providers import openroute, valhalla
from .upstream import UpstreamError
from .vehicle import NoRouteError

log = logging.getLogger(__name__)

WANTED = 3
MAX_SHARED = 0.75  # two routes that share more than this are the same route to a driver
MAX_SHARED_LAST_RESORT = 0.95  # better a similar third option than none
MAX_SLOWDOWN = 1.75  # a detour longer than this is not a real option
MAX_RETRACED = 0.03
# Where to put a detour point: how far along the direct line, and how far to its side.
# Both are shares of the straight-line distance. The gentlest detours come first.
DETOURS = ((0.5, 0.1), (0.5, -0.1), (0.5, 0.2), (0.5, -0.2), (0.33, -0.3), (0.67, -0.3), (0.33, 0.3), (0.67, 0.3))
CACHE_SECONDS = 24 * 3600  # roads rarely change


@dataclass(frozen=True)
class RouteSet:
    tracks: list[Track]  # fastest first
    complete: bool  # False if a lookup failed, so other routes may exist


def truck_routes(origin: Point, dest: Point, load_lb: float) -> RouteSet:
    provider = openroute if settings.ORS_API_KEY else valhalla
    try:
        # Ask for one spare, because two of the answers may be nearly the same road.
        first = _lookup(provider, [origin, dest], load_lb, alternates=WANTED)
    except UpstreamError:
        if provider is valhalla:
            raise
        log.warning("OpenRouteService failed, using Valhalla")
        provider = valhalla
        first = _lookup(provider, [origin, dest], load_lb, alternates=WANTED)

    routes, complete, spare = _add_distinct([], first), True, list(first)
    # Alternatives are rare on long trips. Fill the gap by driving through a
    # main road to each side of the direct line, keeping only sensible, different results.
    limit = routes[0].duration * MAX_SLOWDOWN
    for along, side in DETOURS:
        if len(routes) >= WANTED:
            break
        try:
            found = _lookup(provider, [origin, _side_point(origin, dest, along, side), dest], load_lb)
        except NoRouteError:
            continue
        except UpstreamError:
            complete = False
            break  # the service is struggling, so do not keep asking
        sensible = [t for t in found if t.duration <= limit and _retraced(t) <= MAX_RETRACED]
        routes = _add_distinct(routes, sensible)
        spare += sensible
    routes = _add_distinct(routes, spare, MAX_SHARED_LAST_RESORT)
    return RouteSet(sorted(routes, key=lambda track: track.duration), complete)


def _lookup(provider, stops: list[Point], load_lb: float, alternates: int = 0) -> list[Track]:
    """Remember every answer, so trying again after a failure only asks for what is missing."""
    places = ";".join(f"{lat:.4f},{lon:.4f}" for lat, lon in stops)
    key = f"route:{provider.__name__}:{places}:{load_lb:.0f}"
    found = cache.get(key)
    if found is None:
        try:
            found = provider.routes(stops, load_lb, alternates)
        except NoRouteError as error:
            found = error
        cache.set(key, found, CACHE_SECONDS)
    if isinstance(found, NoRouteError):
        raise found
    return found


def _side_point(origin: Point, dest: Point, along: float, side: float) -> Point:
    straight, heading = haversine(origin, dest), bearing(origin, dest)
    on_line = destination(origin, heading, straight * along)
    return destination(on_line, (heading + 90) % 360, straight * side)


def _add_distinct(routes: list[Track], candidates: list[Track], limit: float = MAX_SHARED) -> list[Track]:
    routes = list(routes)
    for track in candidates:
        if len(routes) < WANTED and all(shared(track, other) <= limit for other in routes):
            routes.append(track)
    return routes


def shared(track: Track, other: Track) -> float:
    """Share of a track's samples that lie on (or right beside) another track."""
    step = max(min(track.length, other.length) / 200, 0.05)
    size = max(step / 50, 0.002)  # degrees, always wider than the gap between samples
    cells = set()
    for lat, lon in _samples(other, step):
        i, j = round(lat / size), round(lon / size)
        cells.update((i + di, j + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1))
    samples = _samples(track, step)
    return sum((round(a / size), round(b / size)) in cells for a, b in samples) / len(samples)


def _retraced(track: Track) -> float:
    """Share of a track driven twice, which means it went down a road and came back."""
    step, seen, repeated = 0.25, {}, 0
    samples = _samples(track, step)
    for i, (lat, lon) in enumerate(samples):
        first = seen.setdefault((round(lat / 0.002), round(lon / 0.002)), i)
        repeated += i - first > 8
    return repeated / len(samples)


def _samples(track: Track, step: float) -> list[Point]:
    return [track.at(i * step)[0] for i in range(int(track.length / step) + 1)]

"""Builds a trip plan: routes, checkpoints, weather, risk, ranking and the heatmap."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from .geo import Point, Track, bearing, destination, haversine, simplify
from .naming import route_names
from .ranking import Summary, explain, rank, spans, summarise
from .risk import Level, classify
from .routing import WANTED, RouteSet, truck_routes
from .vehicle import EMPTY_TRUCK_LB, LEGAL_GROSS_LB
from .weather import HORIZON_DAYS, HOUR, Forecast, forecasts, snap, timezone_at

HEATMAP_HOURS = 48
HEATMAP_CELLS = 130
CHECKPOINT_CELLS = 230  # Open-Meteo allows 600 places a minute, so leave room for a second trip
CELL_SIZES = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1.0, 1.5)  # degrees
DRIVING_LIMIT_HOURS = 11
SHORTEST_TRIP_MI = 1


class TripError(Exception):
    """The request is valid but the trip cannot be planned. Safe to show to the user."""


@dataclass(frozen=True)
class Trip:
    origin: Point
    destination: Point
    departure: datetime  # naive: the wall-clock time at the origin
    load_lb: float
    interval_mi: int


@dataclass(frozen=True)
class Stop:
    mile: float
    point: Point
    seconds: float


def plan(trip: Trip) -> dict:
    if haversine(trip.origin, trip.destination) < SHORTEST_TRIP_MI:
        raise TripError("The origin and destination are the same place.")
    zone = timezone_at(trip.origin)
    departure = trip.departure.replace(tzinfo=ZoneInfo(zone)).timestamp()
    now = datetime.now(UTC)
    if departure < (now - timedelta(hours=1)).timestamp():
        raise TripError("The departure time has already passed at the origin.")

    found = truck_routes(trip.origin, trip.destination, trip.load_lb)
    tracks = found.tracks
    end = departure + max(HEATMAP_HOURS * HOUR, *(track.duration for track in tracks)) + HOUR
    if end > (now + timedelta(days=HORIZON_DAYS - 2)).timestamp():
        raise TripError("The trip ends after the forecast does. Choose an earlier departure.")

    stops = [_stops(track, trip.interval_mi) for track in tracks]
    cell = _cell_size([s.point for route in stops for s in route], CHECKPOINT_CELLS)
    heat_places = _corridor(tracks)
    places = {snap(s.point, cell) for route in stops for s in route} | heat_places
    weather = forecasts(places, departure, end)

    routes, summaries = [], []
    for name, track, marks in zip(route_names(tracks), tracks, stops):
        checkpoints = [_checkpoint(s, weather[snap(s.point, cell)], departure, trip) for s in marks]
        miles = [s.mile for s in marks]
        summary = summarise(miles, [Level(c["level"]) for c in checkpoints], track.duration)
        summaries.append(summary)
        routes.append(_route(name, track, miles, checkpoints, summary, departure))

    order = rank(summaries)
    for place, i in enumerate(order, start=1):
        routes[i]["rank"] = place
    best, second = summaries[order[0]], summaries[order[1]] if len(order) > 1 else None
    return {
        "trip": {
            "departure": departure,
            "timezone": zone,
            "load_lb": trip.load_lb,
            "interval_mi": trip.interval_mi,
        },
        "recommendation": {"safe": best.passable, "reason": explain(best, second)},
        "notices": _notices(trip, found),
        "routes": [routes[i] for i in order],
        "heatmap": _heatmap(heat_places, weather, departure, trip.load_lb),
    }


def _stops(track: Track, interval: int) -> list[Stop]:
    """A checkpoint at the start, every `interval` miles, and at the destination."""
    marks = [float(m) for m in range(0, int(track.length) + 1, interval) if m < track.length]
    return [Stop(m, *track.at(m)) for m in [*marks, track.length]]


def _checkpoint(stop: Stop, forecast: Forecast, departure: float, trip: Trip) -> dict:
    eta = departure + stop.seconds
    now = forecast.at(eta)
    risk = classify(now.wind, now.rain, now.snow, trip.load_lb)
    return {
        "mile": round(stop.mile, 1),
        "lat": round(stop.point[0], 5),
        "lon": round(stop.point[1], 5),
        "eta": round(eta),
        "timezone": forecast.timezone,
        "wind": round(now.wind, 1),
        "gust": round(now.gust, 1),
        "rain": round(now.rain, 2),
        "snow": round(now.snow, 2),
        "level": risk.level,
        "causes": risk.causes,
        "load_rule": risk.load_rule if "wind" in risk.causes else None,
    }


def _route(name: str, track: Track, miles: list[float], checkpoints: list, summary: Summary, departure: float) -> dict:
    return {
        "name": name,
        "miles": round(track.length, 1),
        "seconds": round(track.duration),
        "arrival": round(departure + track.duration),
        "arrival_timezone": checkpoints[-1]["timezone"],
        "passable": summary.passable,
        "miles_by_level": [round(m, 1) for m in summary.miles_by_level],
        "average_risk": round(summary.average_risk, 2),
        "checkpoints": checkpoints,
        "segments": _segments(track, miles, checkpoints),
        "track": _timeline(track),
    }


def _segments(track: Track, miles: list[float], checkpoints: list) -> list[dict]:
    """The route line cut where the risk level changes, as [lon, lat] for GeoJSON."""
    merged: list[list] = []
    for (start, end), checkpoint in zip(spans(miles), checkpoints):
        if merged and merged[-1][0] == checkpoint["level"]:
            merged[-1][2] = end
        else:
            merged.append([checkpoint["level"], start, end])
    tolerance = min(max(track.length / 40_000, 0.003), 0.03)
    return [
        {
            "level": level,
            "coordinates": [
                [round(lon, 5), round(lat, 5)] for lat, lon in simplify(track.between(start, end), tolerance)
            ],
        }
        for level, start, end in merged
    ]


def _timeline(track: Track) -> list[list[float]]:
    """[seconds, lon, lat] along the route, so the map can show the truck at any time."""
    count = 400
    marks = (track.at(track.length * i / count) for i in range(count + 1))
    return [[round(seconds), round(lon, 5), round(lat, 5)] for (lat, lon), seconds in marks]


def _cell_size(points: list[Point], limit: int) -> float:
    """The finest grid that keeps the number of forecasts within the limit."""
    for size in CELL_SIZES:
        if len({snap(point, size) for point in points}) <= limit:
            return size
    return CELL_SIZES[-1]


def _corridor(tracks: list[Track]) -> set[Point]:
    """Grid cells on the routes and to both sides of them, for the heatmap."""
    width = min(max(max(t.length for t in tracks) * 0.03, 6), 30)
    points = []
    for track in tracks:
        step = max(track.length / 150, 1)
        for i in range(int(track.length / step) + 1):
            here, ahead = track.at(i * step)[0], track.at((i + 1) * step)[0]
            side = bearing(here, ahead) + 90
            points += [here, destination(here, side, width), destination(here, side, -width)]
    sizes = [size for size in (0.05, *CELL_SIZES)]
    for size in sizes:
        cells = {snap(point, size) for point in points}
        if len(cells) <= HEATMAP_CELLS:
            return cells
    return cells


def _heatmap(places: set[Point], weather: dict[Point, Forecast], start: float, load_lb: float) -> dict:
    points = []
    for lat, lon in sorted(places):
        hours = [weather[lat, lon].at(start + h * HOUR) for h in range(HEATMAP_HOURS + 1)]
        points.append(
            {
                "lat": lat,
                "lon": lon,
                "risk": [classify(w.wind, w.rain, w.snow, load_lb).level for w in hours],
                "wind": [round(w.wind) for w in hours],
                "rain": [round(w.rain, 2) for w in hours],
                "snow": [round(w.snow, 1) for w in hours],
            }
        )
    return {"start": start, "hours": HEATMAP_HOURS, "points": points}


def _notices(trip: Trip, found: RouteSet) -> list[str]:
    notices = []
    if not found.complete:
        notices.append(
            "The routing service did not answer every request, so other routes may exist. Try again shortly."
        )
    elif len(found.tracks) < WANTED:
        notices.append(f"Only {len(found.tracks)} of {WANTED} different truck routes could be found for this trip.")
    if min(track.duration for track in found.tracks) > DRIVING_LIMIT_HOURS * HOUR:
        notices.append("ETAs assume non-stop driving. This trip is over the 11-hour limit, so add your rest stops.")
    if EMPTY_TRUCK_LB + trip.load_lb > LEGAL_GROSS_LB:
        notices.append("With this load, a typical truck is over the 80,000 lb federal gross limit and needs a permit.")
    return notices

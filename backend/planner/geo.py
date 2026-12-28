"""Small geometry helpers. Points are (lat, lon) in degrees, distances are miles."""

from bisect import bisect_right
from dataclasses import dataclass
from math import asin, atan2, cos, degrees, hypot, radians, sin, sqrt

EARTH_RADIUS_MI = 3958.8
MILES_PER_DEGREE = 69.0

Point = tuple[float, float]


def haversine(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(sqrt(h))


def destination(origin: Point, bearing_deg: float, miles: float) -> Point:
    lat, lon, bearing, d = *map(radians, (*origin, bearing_deg)), miles / EARTH_RADIUS_MI
    lat2 = asin(sin(lat) * cos(d) + cos(lat) * sin(d) * cos(bearing))
    lon2 = lon + atan2(sin(bearing) * sin(d) * cos(lat), cos(d) - sin(lat) * sin(lat2))
    return degrees(lat2), degrees(lon2)


def bearing(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    y = sin(lon2 - lon1) * cos(lat2)
    x = cos(lat1) * sin(lat2) - sin(lat1) * cos(lat2) * cos(lon2 - lon1)
    return degrees(atan2(y, x)) % 360


def decode_polyline(encoded: str, precision: int = 6) -> list[Point]:
    points, index, lat, lon, factor = [], 0, 0, 0, 10**precision
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


def simplify(points: list[Point], tolerance_mi: float) -> list[Point]:
    """Douglas-Peucker, without recursion so long routes cannot overflow the stack."""
    if len(points) < 3:
        return points
    scale = cos(radians(points[0][0]))
    xy = [(lon * scale * MILES_PER_DEGREE, lat * MILES_PER_DEGREE) for lat, lon in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (x1, y1), (x2, y2) = xy[first], xy[last]
        dx, dy = x2 - x1, y2 - y1
        length = hypot(dx, dy)
        worst, index = tolerance_mi, None
        for i in range(first + 1, last):
            px, py = xy[i][0] - x1, xy[i][1] - y1
            distance = abs(dx * py - dy * px) / length if length else hypot(px, py)
            if distance > worst:
                worst, index = distance, i
        if index is not None:
            keep.add(index)
            stack += [(first, index), (index, last)]
    return [points[i] for i in sorted(keep)]


@dataclass(frozen=True)
class Track:
    """A driven line. miles[i] and seconds[i] are measured from the start to points[i]."""

    points: list[Point]
    miles: list[float]
    seconds: list[float]

    @property
    def length(self) -> float:
        return self.miles[-1]

    @property
    def duration(self) -> float:
        return self.seconds[-1]

    def at(self, mile: float) -> tuple[Point, float]:
        """Position and elapsed seconds at a distance along the track."""
        i = min(max(bisect_right(self.miles, mile), 1), len(self.miles) - 1)
        start, end = self.miles[i - 1], self.miles[i]
        f = min(max((mile - start) / (end - start), 0), 1) if end > start else 0
        (lat1, lon1), (lat2, lon2) = self.points[i - 1], self.points[i]
        seconds = self.seconds[i - 1] + f * (self.seconds[i] - self.seconds[i - 1])
        return (lat1 + f * (lat2 - lat1), lon1 + f * (lon2 - lon1)), seconds

    def between(self, start: float, end: float) -> list[Point]:
        """The part of the line from one mile mark to another, both ends included."""
        first, last = bisect_right(self.miles, start), bisect_right(self.miles, end)
        inner = [p for p, m in zip(self.points[first:last], self.miles[first:last]) if m < end]
        return [self.at(start)[0], *inner, self.at(end)[0]]

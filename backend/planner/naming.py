"""Names routes by the cities they pass, such as "Via Des Moines and Omaha".

Road names would be the obvious choice, but the routing data labels long stretches of interstate
with the wrong road or with none.
"""

import csv
from functools import cache
from pathlib import Path

from .geo import Track, haversine

CELL = 0.15  # degrees; with its neighbours, "on the route" means within about 10 to 20 miles


@cache
def _cities() -> list[tuple[str, float, float]]:
    """US and Canadian places above 5,000 people, largest first. From GeoNames, CC BY 4.0."""
    with open(Path(__file__).with_name("cities.csv"), encoding="utf-8") as file:
        return [(row["name"], float(row["lat"]), float(row["lon"])) for row in csv.DictReader(file)]


def route_names(tracks: list[Track]) -> list[str]:
    passed = [_passed(track) for track in tracks]
    names = []
    for i, cities in enumerate(passed):
        elsewhere = {city for j, others in enumerate(passed) if j != i for city in others}
        # The cities only this route passes say the most. Otherwise use its largest ones.
        best = [c for c in cities if c not in elsewhere] or list(cities)
        apart = [c for c in best if haversine(c[1:], best[0][1:]) > tracks[i].length * 0.1]
        top = best[:1] + apart[:1]  # not a city and its own suburb
        top.sort(key=cities.get)
        name = "Via " + " and ".join(city[0] for city in top) if top else f"Option {i + 1}"
        names.append(name if name not in names else f"{name} (option {i + 1})")
    return names


def _passed(track: Track) -> dict[tuple, float]:
    """Cities on the route, largest first, with the mile where it passes them. Skips both ends."""
    cells: dict[tuple[int, int], float] = {}
    for mile in range(0, int(track.length) + 1, 4):
        (lat, lon), _ = track.at(mile)
        cells.setdefault((round(lat / CELL), round(lon / CELL)), mile)
    margin = max(track.length * 0.1, 15)
    start, end = track.points[0], track.points[-1]
    found = {}
    for city in _cities():
        _, lat, lon = city
        i, j = round(lat / CELL), round(lon / CELL)
        near = [cells[k] for di in (-1, 0, 1) for dj in (-1, 0, 1) if (k := (i + di, j + dj)) in cells]
        if near and haversine((lat, lon), start) > margin and haversine((lat, lon), end) > margin:
            found[city] = min(near)
    return found

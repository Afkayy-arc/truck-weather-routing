"""Hourly forecasts from Open-Meteo, for many places at once."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from django.conf import settings
from django.core.cache import cache

from .geo import Point
from .upstream import UpstreamError, fetch

HORIZON_DAYS = 15  # Open-Meteo forecasts 16 days, today included
BATCH = 80
CACHE_SECONDS = 15 * 60
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
HOUR = 3600


@dataclass(frozen=True)
class Weather:
    wind: float  # sustained, mph
    gust: float  # mph
    rain: float  # in/hr
    snow: float  # in/hr


@dataclass(frozen=True)
class Forecast:
    """Hourly values for one place. `start` is the epoch second of the first value."""

    timezone: str
    start: int
    wind: list[float]
    gust: list[float]
    rain: list[float]
    snow: list[float]

    def at(self, epoch: float) -> Weather:
        """Weather at a moment in time.

        Wind is a reading taken on the hour, so it is interpolated. Rain and snow are totals
        for the hour before their timestamp, so 14:20 uses the value stamped 15:00.
        """
        position = (epoch - self.start) / HOUR
        hour = int(position)
        if position < 0 or hour + 1 >= len(self.wind):
            raise UpstreamError("The forecast does not cover the whole trip.")
        f = position - hour
        return Weather(
            wind=self.wind[hour] * (1 - f) + self.wind[hour + 1] * f,
            gust=self.gust[hour] * (1 - f) + self.gust[hour + 1] * f,
            rain=self.rain[hour + 1],
            snow=self.snow[hour + 1],
        )


def snap(point: Point, size: float) -> Point:
    """The centre of the grid cell a point is in, so nearby points share one forecast."""
    return round(round(point[0] / size) * size, 4), round(round(point[1] / size) * size, 4)


def forecasts(places: set[Point], start: float, end: float) -> dict[Point, Forecast]:
    """Forecasts covering start to end (epoch seconds) for every place."""
    # Dates are read in each place's own timezone, so pad a day on both sides.
    first = datetime.fromtimestamp(start, UTC).date() - timedelta(days=1)
    last = datetime.fromtimestamp(end, UTC).date() + timedelta(days=1)
    last = min(last, datetime.now(UTC).date() + timedelta(days=HORIZON_DAYS - 1))
    keys = {f"weather:{lat},{lon}:{first}:{last}": (lat, lon) for lat, lon in places}
    cached = cache.get_many(keys)
    found = {keys[key]: forecast for key, forecast in cached.items()}
    missing = sorted(places - found.keys())
    batches = [missing[i : i + BATCH] for i in range(0, len(missing), BATCH)]
    if batches:
        with ThreadPoolExecutor(min(len(batches), 6)) as pool:
            for batch, result in zip(batches, pool.map(lambda b: _load(b, first, last), batches)):
                found.update(zip(batch, result))
        cache.set_many({key: found[place] for key, place in keys.items()}, CACHE_SECONDS)
    return found


def timezone_at(place: Point) -> str:
    today = datetime.now(UTC).date()
    lat, lon = snap(place, 0.05)
    key = f"timezone:{lat},{lon}"
    name = cache.get(key)
    if name is None:
        name = _load([(lat, lon)], today, today + timedelta(days=1))[0].timezone
        cache.set(key, name, 24 * HOUR)
    return name


def _load(places: list[Point], first: date, last: date) -> list[Forecast]:
    query = {
        "latitude": ",".join(str(lat) for lat, _ in places),
        "longitude": ",".join(str(lon) for _, lon in places),
        "hourly": ",".join(FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "auto",
        "start_date": first.isoformat(),
        "end_date": last.isoformat(),
    }
    response = fetch("weather", "GET", settings.WEATHER_URL, params=query)
    if response.status_code != 200:
        raise UpstreamError("The weather service could not forecast this trip.")
    data = response.json()
    return [_parse(item) for item in (data if isinstance(data, list) else [data])]


def _parse(item: dict) -> Forecast:
    hourly = item["hourly"]
    length = len(hourly["time"])
    # The last hours can be empty. Cut them off, so a gap is an error and never "calm weather".
    while length and any(hourly[name][length - 1] is None for name in FIELDS):
        length -= 1
    wind, gust, rain, showers, snow = (hourly[name][:length] for name in FIELDS)
    if not length or any(None in values for values in (wind, gust, rain, showers, snow)):
        raise UpstreamError("The weather service returned an incomplete forecast. Try again shortly.")
    total_rain = [round(a + b, 3) for a, b in zip(rain, showers)]
    return Forecast(item["timezone"], hourly["time"][0], wind, gust, total_rain, snow)

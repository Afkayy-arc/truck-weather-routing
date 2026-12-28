"""The assessment's risk table and load rules. Pure functions, no I/O.

The table leaves small gaps (34 to 35 mph) and shares some edges (0.25 in/hr is in two
columns). Both are read the cautious way: a level starts at its lower bound and runs up to
the next one, so 34.9 mph is Moderate and exactly 0.25 in/hr is High. The exceptions are the
top of the rain and snow columns, which the table writes as ">1.00" and ">3.0".
"""

from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


# Lower bounds of Moderate, High and Severe.
WIND_BOUNDS = (25, 35, 45)
RAIN_BOUNDS = (0.10, 0.25, 0.50)
SNOW_BOUNDS = (0.5, 1.0, 2.0)

WIND_NO_TRAVEL = 55  # at or above
RAIN_NO_TRAVEL = 1.00  # strictly above
SNOW_NO_TRAVEL = 3.0  # strictly above

NO_TRAVEL_LOAD_LB = 30_000  # strictly above, with 45-54 mph wind
SEVERE_LOAD_LB = 40_000  # strictly above, with 35-44 mph wind


@dataclass(frozen=True)
class Risk:
    level: Level
    wind: Level
    rain: Level
    snow: Level
    load_rule: str | None  # set when the load made the wind level worse

    @property
    def causes(self) -> list[str]:
        """The conditions that set the overall level. Empty when it is Low."""
        if self.level == Level.LOW:
            return []
        return [name for name in ("wind", "rain", "snow") if getattr(self, name) == self.level]


def _band(value: float, bounds: tuple[float, float, float]) -> Level:
    return Level(sum(value >= bound for bound in bounds))


def wind_level(mph: float) -> Level:
    return Level.NO_TRAVEL if mph >= WIND_NO_TRAVEL else _band(mph, WIND_BOUNDS)


def rain_level(in_per_hr: float) -> Level:
    return Level.NO_TRAVEL if in_per_hr > RAIN_NO_TRAVEL else _band(in_per_hr, RAIN_BOUNDS)


def snow_level(in_per_hr: float) -> Level:
    return Level.NO_TRAVEL if in_per_hr > SNOW_NO_TRAVEL else _band(in_per_hr, SNOW_BOUNDS)


def classify(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Risk:
    """Overall risk is the worst single condition, after the load rules are applied to wind."""
    wind = wind_level(wind_mph)
    load_rule = None
    if wind == Level.SEVERE and load_lb > NO_TRAVEL_LOAD_LB:
        wind, load_rule = Level.NO_TRAVEL, "45-54 mph wind with more than 30,000 lb"
    elif wind == Level.HIGH and load_lb > SEVERE_LOAD_LB:
        wind, load_rule = Level.SEVERE, "35-44 mph wind with more than 40,000 lb"
    rain, snow = rain_level(rain_in_hr), snow_level(snow_in_hr)
    return Risk(max(wind, rain, snow), wind, rain, snow, load_rule)

"""Turns checkpoint risks into route summaries, and picks the route to recommend."""

from collections.abc import Sequence
from dataclasses import dataclass

from .risk import Level


@dataclass(frozen=True)
class Summary:
    miles: float
    seconds: float
    miles_by_level: tuple[float, ...]  # indexed by Level
    average_risk: float  # 0 (all Low) to 4 (all No Travel), weighted by miles

    @property
    def passable(self) -> bool:
        return self.miles_by_level[Level.NO_TRAVEL] == 0

    @property
    def order(self) -> tuple[float, ...]:
        """Sort key: No Travel miles, then the four rules from the brief in order.

        Values are rounded to what the user sees, so invisible differences cannot decide.
        This matters most for average risk: ten Moderate miles average 0.03 on a 400-mile route
        and 0.02 on a 500-mile one, and that must not send a driver on a four-hour detour.
        """
        by_level = self.miles_by_level
        return (
            round(by_level[Level.NO_TRAVEL], 1),
            round(by_level[Level.SEVERE], 1),
            round(by_level[Level.HIGH], 1),
            round(self.average_risk, 1),
            round(self.seconds / 60),
        )


def spans(marks: Sequence[float]) -> list[tuple[float, float]]:
    """The stretch each checkpoint stands for: halfway to its neighbour on both sides."""
    middles = [(a + b) / 2 for a, b in zip(marks, marks[1:])]
    return list(zip([marks[0], *middles], [*middles, marks[-1]]))


def summarise(marks: Sequence[float], levels: Sequence[Level], seconds: float) -> Summary:
    by_level = [0.0] * len(Level)
    for (start, end), level in zip(spans(marks), levels):
        by_level[level] += end - start
    total = sum(by_level)
    average = sum(level * miles for level, miles in enumerate(by_level)) / total
    return Summary(total, seconds, tuple(by_level), average)


def rank(summaries: Sequence[Summary]) -> list[int]:
    """Indexes of the routes, best first."""
    return sorted(range(len(summaries)), key=lambda i: summaries[i].order)


def explain(best: Summary, runner_up: Summary | None) -> str:
    """One sentence naming the rule that decided it."""
    if not best.passable:
        miles = best.miles_by_level[Level.NO_TRAVEL]
        return f"Every route crosses No Travel weather. The least affected has {miles:.0f} mi of it."
    if runner_up is None:
        return "This is the only truck route found."
    if not runner_up.passable:
        return "It is the only route without a No Travel stretch."
    names = ("", "Severe miles", "High miles", "average risk", "travel time")
    for i, (mine, other) in enumerate(zip(best.order, runner_up.order)):
        if mine == other or not i:
            continue
        if i == 4:
            return f"The next best route has about the same weather risk, and this one is {_time(other - mine)} faster."
        values = f"{mine:.1f} against {other:.1f}"
        text = f"It has the lowest {names[i]}" if i == 3 else f"It has the fewest {names[i]}"
        extra = best.order[4] - runner_up.order[4]
        cost = f", for {_time(extra)} more driving" if extra > 0 else ""
        return f"{text}: {values} on the next best route{cost}."
    return "It ties with the next best route on risk and travel time."


def _time(minutes: float) -> str:
    hours, rest = divmod(round(minutes), 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"

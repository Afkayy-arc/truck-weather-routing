"""The truck every route is planned for: a loaded US tractor with a 53 ft trailer."""

EMPTY_TRUCK_LB = 33_000
LEGAL_GROSS_LB = 80_000
HEIGHT_M = 4.11  # 13 ft 6 in
WIDTH_M = 2.6  # 8 ft 6 in
LENGTH_M = 21.5  # about 70 ft
LB_TO_KG = 0.45359237


class NoRouteError(Exception):
    """There is no truck route between the two places. Safe to show to the user."""


def gross_kg(load_lb: float) -> float:
    return (EMPTY_TRUCK_LB + load_lb) * LB_TO_KG

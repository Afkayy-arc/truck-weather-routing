from django.test import SimpleTestCase

from planner.risk import Level, classify, rain_level, snow_level, wind_level

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Level


class ThresholdTests(SimpleTestCase):
    """Every edge in the brief's table, from both sides."""

    def check(self, function, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(function(value), expected)

    def test_wind(self):
        self.check(
            wind_level,
            [(0, LOW), (24.9, LOW), (25, MODERATE), (34.9, MODERATE), (35, HIGH), (44.9, HIGH)]
            + [(45, SEVERE), (54.9, SEVERE), (55, NO_TRAVEL), (90, NO_TRAVEL)],
        )

    def test_rain(self):
        self.check(
            rain_level,
            [(0, LOW), (0.09, LOW), (0.10, MODERATE), (0.24, MODERATE), (0.25, HIGH), (0.49, HIGH)]
            + [(0.50, SEVERE), (1.00, SEVERE), (1.01, NO_TRAVEL)],
        )

    def test_snow(self):
        self.check(
            snow_level,
            [(0, LOW), (0.49, LOW), (0.5, MODERATE), (0.99, MODERATE), (1.0, HIGH), (1.99, HIGH)]
            + [(2.0, SEVERE), (3.0, SEVERE), (3.01, NO_TRAVEL)],
        )


class LoadRuleTests(SimpleTestCase):
    def test_wind_and_load(self):
        cases = [
            (55, 0, NO_TRAVEL),  # any load
            (45, 30_000, SEVERE),  # the rule is "more than" 30,000 lb
            (45, 30_001, NO_TRAVEL),
            (54.9, 30_001, NO_TRAVEL),
            (44.9, 40_000, HIGH),  # the rule is "more than" 40,000 lb
            (44.9, 40_001, SEVERE),
            (35, 40_001, SEVERE),
            (34.9, 80_000, MODERATE),  # load does not matter below 35 mph
        ]
        for wind, load, expected in cases:
            with self.subTest(wind=wind, load=load):
                self.assertEqual(classify(wind, 0, 0, load).level, expected)

    def test_rule_is_reported_only_when_it_changed_the_level(self):
        self.assertIsNone(classify(45, 0, 0, 10_000).load_rule)
        self.assertIsNotNone(classify(45, 0, 0, 35_000).load_rule)

    def test_worst_condition_wins(self):
        risk = classify(wind_mph=26, rain_in_hr=0.6, snow_in_hr=0, load_lb=20_000)
        self.assertEqual((risk.level, risk.causes), (SEVERE, ["rain"]))

    def test_low_risk_has_no_cause(self):
        self.assertEqual(classify(5, 0, 0, 45_000).causes, [])

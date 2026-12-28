from django.test import SimpleTestCase

from planner.ranking import Summary, explain, rank, spans, summarise
from planner.risk import Level


def route(low=100.0, moderate=0.0, high=0.0, severe=0.0, no_travel=0.0, average=0.0, hours=2.0):
    levels = (low, moderate, high, severe, no_travel)
    return Summary(sum(levels), hours * 3600, levels, average)


class SummaryTests(SimpleTestCase):
    def test_spans_cover_the_route_once(self):
        self.assertEqual(spans([0, 10, 20, 24]), [(0, 5), (5, 15), (15, 22), (22, 24)])

    def test_miles_and_average_are_weighted_by_distance(self):
        summary = summarise([0, 10, 20], [Level.LOW, Level.HIGH, Level.SEVERE], 60)
        self.assertEqual(summary.miles_by_level, (5, 0, 10, 5, 0))
        self.assertAlmostEqual(summary.average_risk, (10 * 2 + 5 * 3) / 20)


class RankTests(SimpleTestCase):
    def assert_first_wins(self, first, second):
        self.assertEqual(rank([second, first]), [1, 0])

    def test_each_rule_beats_all_the_later_ones(self):
        self.assert_first_wins(route(severe=1, high=90, average=2, hours=9), route(severe=2))
        self.assert_first_wins(route(high=1, average=2, hours=9), route(high=2))
        self.assert_first_wins(route(average=0.2, hours=9), route(average=0.3))
        self.assert_first_wins(route(hours=2), route(hours=2.1))

    def test_no_travel_loses_to_any_passable_route(self):
        self.assert_first_wins(route(severe=99, average=3, hours=20), route(no_travel=0.5))

    def test_a_trivial_risk_difference_does_not_justify_a_long_detour(self):
        self.assert_first_wins(route(average=0.03, hours=7.4), route(average=0.02, hours=11.4))


class ExplainTests(SimpleTestCase):
    def test_names_the_deciding_rule_and_its_cost(self):
        text = explain(route(severe=5, hours=3), route(severe=20, hours=2.5))
        self.assertIn("fewest Severe miles: 5.0 against 20.0", text)
        self.assertIn("30 min more driving", text)

    def test_time_decides_when_risk_is_equal(self):
        self.assertIn("6 min faster", explain(route(hours=2), route(hours=2.1)))

    def test_warns_when_every_route_is_blocked(self):
        self.assertIn("Every route crosses No Travel", explain(route(no_travel=12), route(no_travel=30)))

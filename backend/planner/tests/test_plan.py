"""The whole request, with only the outside services replaced."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from planner.geo import Track, haversine
from planner.naming import route_names
from planner.providers import openroute, valhalla
from planner.routing import RouteSet, shared, truck_routes
from planner.upstream import UpstreamError
from planner.vehicle import NoRouteError
from planner.weather import Forecast, _parse

ORIGIN, DEST = (41.0, -96.0), (41.0, -94.0)
ZONE = "America/Chicago"


def line(*points, mph=50):
    miles = [0.0]
    for a, b in zip(points, points[1:]):
        miles.append(miles[-1] + haversine(a, b))
    return Track(list(points), miles, [m / mph * 3600 for m in miles])


DIRECT = line(ORIGIN, DEST)
NORTH = line(ORIGIN, (41.6, -95.0), DEST)
SOUTH = line(ORIGIN, (40.4, -95.0), DEST, mph=45)


def weather(start, wind=lambda place, hour: 5.0, rain=lambda place, hour: 0.0):
    def fake(places, first, last):
        hours = range(24 * 7)
        begin = int(start) - 24 * 3600
        begin -= begin % 3600
        return {
            p: Forecast(
                ZONE,
                begin,
                [wind(p, h - 24) for h in hours],
                [wind(p, h - 24) * 1.4 for h in hours],
                [rain(p, h - 24) for h in hours],
                [0.0 for _ in hours],
            )
            for p in places
        }

    return fake


class PlanTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.departure = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=30)

    def plan(self, tracks=(DIRECT, NORTH, SOUTH), complete=True, wind=None, **changes):
        from zoneinfo import ZoneInfo

        body = {
            "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
            "destination": {"lat": DEST[0], "lon": DEST[1]},
            "departure": self.departure.astimezone(ZoneInfo(ZONE)).strftime("%Y-%m-%dT%H:%M"),
            "load_lb": 42_000,
            "interval_mi": 25,
        } | changes
        fake = weather(self.departure.timestamp(), **({"wind": wind} if wind else {}))
        with (
            patch("planner.service.timezone_at", return_value=ZONE),
            patch("planner.service.truck_routes", return_value=RouteSet(list(tracks), complete)),
            patch("planner.service.forecasts", side_effect=fake),
        ):
            return self.client.post("/api/plan", body, content_type="application/json")

    def test_calm_weather_recommends_the_fastest(self):
        data = self.plan().json()
        self.assertEqual([r["rank"] for r in data["routes"]], [1, 2, 3])
        self.assertAlmostEqual(data["routes"][0]["miles"], DIRECT.length, delta=0.1)
        self.assertTrue(data["recommendation"]["safe"])
        self.assertEqual(data["trip"]["departure"], self.departure.timestamp())

    def test_a_longer_route_wins_when_the_direct_one_is_blocked(self):
        data = self.plan(wind=lambda place, hour: 50.0 if 40.8 < place[0] < 41.2 and -95.5 < place[1] < -94.5 else 5.0)
        data = data.json()
        self.assertGreater(data["routes"][0]["miles"], DIRECT.length + 10)
        blocked = data["routes"][-1]
        self.assertFalse(blocked["passable"])
        worst = max(blocked["checkpoints"], key=lambda c: c["level"])
        self.assertEqual((worst["level"], worst["causes"]), (4, ["wind"]))
        self.assertIn("30,000", worst["load_rule"])

    def test_checkpoints_use_the_weather_at_their_own_eta(self):
        # Calm for the first hour, then High wind everywhere.
        data = self.plan(wind=lambda place, hour: 5.0 if hour <= 1 else 40.0, load_lb=10_000).json()
        for checkpoint in data["routes"][0]["checkpoints"]:
            hours = (checkpoint["eta"] - self.departure.timestamp()) / 3600
            if hours <= 1 or hours >= 2:
                self.assertEqual(checkpoint["level"], 0 if hours <= 1 else 2, checkpoint)

    def test_checkpoint_spacing(self):
        for interval in (10, 25, 50):
            route = self.plan(interval_mi=interval).json()["routes"][0]
            miles = [c["mile"] for c in route["checkpoints"]]
            self.assertEqual(miles[:3], [0, interval, 2 * interval])
            self.assertAlmostEqual(miles[-1], route["miles"], places=1)

    def test_miles_by_level_add_up_and_segments_join(self):
        for route in self.plan(wind=lambda place, hour: 20.0 + 10 * hour).json()["routes"]:
            self.assertAlmostEqual(sum(route["miles_by_level"]), route["miles"], delta=0.3)
            for a, b in zip(route["segments"], route["segments"][1:]):
                self.assertEqual(a["coordinates"][-1], b["coordinates"][0])
                self.assertNotEqual(a["level"], b["level"])

    def test_heatmap_covers_0_to_48_hours(self):
        heatmap = self.plan().json()["heatmap"]
        self.assertEqual(heatmap["hours"], 48)
        self.assertTrue(all(len(p[k]) == 49 for p in heatmap["points"] for k in ("risk", "wind", "rain", "snow")))

    def test_failed_lookups_are_not_reported_as_missing_routes(self):
        notices = " ".join(self.plan(tracks=[DIRECT], complete=False).json()["notices"])
        self.assertIn("did not answer", notices)
        self.assertNotIn("could be found", notices)

    def test_rejects_bad_input(self):
        bad = (
            {"load_lb": -1},
            {"load_lb": 90_000},
            {"interval_mi": 30},
            {"departure": "tomorrow"},
            {"departure": "2026-02-31T10:00"},
            {"origin": {"lat": 99, "lon": 0}},
        )
        for changes in bad:
            with self.subTest(changes):
                self.assertEqual(self.plan(**changes).status_code, 400)

    def test_rejects_a_trip_to_the_same_place(self):
        response = self.plan(destination={"lat": ORIGIN[0], "lon": ORIGIN[1]})
        self.assertEqual((response.status_code, "same place" in response.json()["detail"]), (422, True))

    def test_rejects_the_past_and_the_far_future(self):
        for days in (-2, 30):
            departure = (datetime.now(UTC) + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M")
            response = self.plan(departure=departure)
            self.assertEqual(response.status_code, 422)
            self.assertIn("departure", response.json()["detail"].lower())

    def test_service_failure_is_a_clear_503(self):
        with patch("planner.views.plan", side_effect=UpstreamError("The weather service is busy.")):
            response = self.plan()
        self.assertEqual((response.status_code, response.json()), (503, {"detail": "The weather service is busy."}))


class ForecastTests(SimpleTestCase):
    def test_rain_and_showers_add_up_exactly(self):
        hourly = {"time": [0, 3600], "wind_speed_10m": [1, 1], "wind_gusts_10m": [1, 1], "snowfall": [0, 0]}
        item = {"timezone": ZONE, "hourly": hourly | {"rain": [0.01, 0.01], "showers": [0.09, 0.09]}}
        self.assertEqual(_parse(item).rain, [0.1, 0.1])

    def test_a_gap_is_an_error_not_calm_weather(self):
        hourly = {name: [1, None, 1] for name in ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")}
        with self.assertRaises(UpstreamError):
            _parse({"timezone": ZONE, "hourly": hourly | {"time": [0, 3600, 7200]}})

    forecast = Forecast(ZONE, 0, [10, 20, 30], [15, 25, 35], [0.0, 0.1, 0.9], [0.0, 0.0, 0.0])

    def test_wind_is_interpolated_and_rain_uses_the_hour_it_fell_in(self):
        now = self.forecast.at(1.5 * 3600)
        self.assertEqual((now.wind, now.rain), (25, 0.9))

    def test_never_guesses_outside_the_forecast(self):
        for moment in (-1, 3 * 3600):
            with self.assertRaises(UpstreamError):
                self.forecast.at(moment)


@override_settings(ORS_API_KEY="test")
class RoutingTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_near_identical_routes_are_one_route(self):
        almost = line(ORIGIN, (41.001, -95.0), DEST)
        self.assertGreater(shared(almost, DIRECT), 0.95)
        self.assertLess(shared(NORTH, DIRECT), 0.3)

    def test_detours_fill_the_gap_when_too_few_alternatives_exist(self):
        answers = [[DIRECT, DIRECT], NoRouteError("none"), [NORTH], [SOUTH]]
        with patch.object(openroute, "routes", side_effect=answers):
            found = truck_routes(ORIGIN, DEST, 0)
        self.assertEqual((len(found.tracks), found.complete), (3, True))

    def test_a_failed_detour_is_marked_incomplete(self):
        with patch.object(openroute, "routes", side_effect=[[DIRECT], UpstreamError("busy")]):
            found = truck_routes(ORIGIN, DEST, 0)
        self.assertEqual((len(found.tracks), found.complete), (1, False))

    def test_trying_again_only_asks_for_what_is_missing(self):
        answers = [[DIRECT], [NORTH], UpstreamError("busy"), [SOUTH]]
        with patch.object(openroute, "routes", side_effect=answers) as service:
            self.assertFalse(truck_routes(ORIGIN, DEST, 0).complete)
            found = truck_routes(ORIGIN, DEST, 0)
        self.assertEqual((len(found.tracks), found.complete, service.call_count), (3, True, 4))

    def test_a_refusal_is_not_reported_as_no_route(self):
        for status, error in ((400, NoRouteError), (403, UpstreamError)):
            with self.subTest(status), self.assertRaises(error):
                valhalla._check(Mock(status_code=status))

    def test_falls_back_to_valhalla(self):
        with (
            patch.object(openroute, "routes", side_effect=UpstreamError("down")),
            patch("planner.providers.valhalla.routes", return_value=[DIRECT, NORTH, SOUTH]) as backup,
        ):
            self.assertEqual(len(truck_routes(ORIGIN, DEST, 0).tracks), 3)
        backup.assert_called_once()

    def test_openroute_steps_set_miles_and_seconds(self):
        route = {
            "geometry": encode([(41.0, -96.0), (41.0, -95.5), (41.0, -95.0)]),
            "segments": [
                {
                    "steps": [
                        {"distance": 30, "duration": 3600, "way_points": [0, 1]},
                        {"distance": 60, "duration": 3600, "way_points": [1, 2]},
                        {"distance": 0, "duration": 0, "way_points": [2, 2]},
                    ]
                }
            ],
        }
        track = openroute._track(route)
        self.assertEqual((track.miles, track.seconds), ([0, 30, 90], [0, 3600, 7200]))


class NamingTests(SimpleTestCase):
    def test_names_use_the_cities_that_set_a_route_apart(self):
        chicago, denver = (41.88, -87.63), (39.74, -104.98)
        iowa = line(chicago, (41.59, -93.62), (41.26, -95.94), denver)
        kansas = line(chicago, (39.1, -94.58), (39.05, -95.68), denver)
        north, south = route_names([iowa, kansas])
        self.assertIn("Omaha", north)
        self.assertIn("Kansas City", south)

    def test_equal_routes_still_get_different_names(self):
        self.assertEqual(len(set(route_names([DIRECT, DIRECT]))), 2)


def encode(points):
    """Google's polyline format, the reverse of decode_polyline."""
    out, last = "", (0, 0)
    for point in points:
        now = tuple(round(value * 1e5) for value in point)
        for a, b in zip(now, last):
            value = (a - b) << 1 if a >= b else ~((a - b) << 1)
            while value >= 0x20:
                out += chr((0x20 | value & 0x1F) + 63)
                value >>= 5
            out += chr(value + 63)
        last = now
    return out

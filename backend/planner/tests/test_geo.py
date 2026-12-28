from django.test import SimpleTestCase

from planner.geo import Track, bearing, decode_polyline, destination, haversine, simplify


class GeoTests(SimpleTestCase):
    track = Track([(40, -100), (40, -99), (41, -99)], [0, 50, 120], [0, 3600, 9000])

    def test_known_distance(self):
        self.assertAlmostEqual(haversine((41.8781, -87.6298), (39.7392, -104.9903)), 919, delta=2)

    def test_destination_and_bearing_are_inverse(self):
        there = destination((40, -100), 63, 50)
        self.assertAlmostEqual(haversine((40, -100), there), 50, places=3)
        self.assertAlmostEqual(bearing((40, -100), there), 63, places=3)

    def test_decodes_googles_reference_polyline(self):
        points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
        self.assertEqual(points, [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])

    def test_position_and_time_use_the_speed_of_that_stretch(self):
        point, seconds = self.track.at(25)
        self.assertEqual((point, seconds), ((40, -99.5), 1800))
        self.assertEqual(self.track.at(120), ((41, -99), 9000))

    def test_between_keeps_corners_and_both_ends(self):
        self.assertEqual(self.track.between(25, 85), [(40, -99.5), (40, -99), (40.5, -99)])

    def test_simplify_drops_only_points_on_the_line(self):
        line = [(40, -100), (40.0000001, -99.5), (40, -99), (41, -99)]
        self.assertEqual(simplify(line, 0.01), [(40, -100), (40, -99), (41, -99)])

from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from routing_api.geo import (
    cm_to_inches,
    haversine_miles,
    kmh_to_mph,
    meters_to_miles,
    miles_to_meters,
    sample_checkpoints,
)

DEPARTURE = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)


class ConversionTests(SimpleTestCase):
    def test_meters_miles_round_trip(self):
        self.assertAlmostEqual(meters_to_miles(1609.344), 1.0)
        self.assertAlmostEqual(miles_to_meters(meters_to_miles(5000)), 5000)

    def test_kmh_to_mph(self):
        self.assertAlmostEqual(kmh_to_mph(100), 62.137, places=2)

    def test_cm_to_inches(self):
        self.assertAlmostEqual(cm_to_inches(2.54), 1.0)


class HaversineTests(SimpleTestCase):
    def test_dallas_to_houston_about_225_miles_straight_line(self):
        miles = haversine_miles(32.7767, -96.7970, 29.7604, -95.3698)
        self.assertTrue(215 < miles < 235, miles)

    def test_same_point_is_zero(self):
        self.assertEqual(haversine_miles(30, -95, 30, -95), 0)


class SamplingTests(SimpleTestCase):
    # Straight east line: 1 degree of longitude at the equator is ~69.09 miles.
    COORDS = [[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]  # [lon, lat]

    def test_checkpoint_spacing_and_endpoints(self):
        checkpoints, total = sample_checkpoints(self.COORDS, 7200, DEPARTURE, 25)
        self.assertAlmostEqual(total, 138.19, delta=0.5)
        self.assertEqual(checkpoints[0]["mile_marker"], 0)
        self.assertAlmostEqual(checkpoints[-1]["mile_marker"], total, delta=0.2)
        marks = [c["mile_marker"] for c in checkpoints]
        self.assertEqual(marks[:4], [0, 25, 50, 75])

    def test_eta_interpolation_constant_speed(self):
        checkpoints, total = sample_checkpoints(self.COORDS, 7200, DEPARTURE, 25)
        self.assertEqual(checkpoints[0]["eta"], DEPARTURE)
        self.assertEqual(checkpoints[-1]["eta"], DEPARTURE + timedelta(seconds=7200))
        # Half the distance should be half the time.
        halfway = min(checkpoints, key=lambda c: abs(c["mile_marker"] - total / 2))
        expected = DEPARTURE + timedelta(seconds=7200 * halfway["mile_marker"] / total)
        self.assertAlmostEqual(
            (halfway["eta"] - expected).total_seconds(), 0, delta=1
        )

    def test_segment_miles_sum_to_total(self):
        checkpoints, total = sample_checkpoints(self.COORDS, 7200, DEPARTURE, 10)
        self.assertAlmostEqual(sum(c["segment_miles"] for c in checkpoints), total, delta=0.1)
        self.assertEqual(checkpoints[-1]["segment_miles"], 0)

    def test_short_route_still_has_origin_and_destination(self):
        coords = [[0.0, 0.0], [0.05, 0.0]]  # about 3.5 miles
        checkpoints, _total = sample_checkpoints(coords, 600, DEPARTURE, 50)
        self.assertEqual(len(checkpoints), 2)

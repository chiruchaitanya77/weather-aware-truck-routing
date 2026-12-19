from django.test import SimpleTestCase

from routing_api.risk import classify, rain_level, recommend, snow_level, summarize_route, wind_level


class WindThresholdTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [(0, 0), (24.9, 0), (25, 1), (34.9, 1), (35, 2), (44.9, 2),
                 (45, 3), (54.9, 3), (55, 4), (80, 4)]
        for mph, expected in cases:
            self.assertEqual(wind_level(mph), expected, f"wind {mph}")


class RainThresholdTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [(0, 0), (0.09, 0), (0.10, 1), (0.24, 1), (0.25, 2), (0.49, 2),
                 (0.50, 3), (1.00, 3), (1.01, 4)]
        for rate, expected in cases:
            self.assertEqual(rain_level(rate), expected, f"rain {rate}")


class SnowThresholdTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [(0, 0), (0.49, 0), (0.5, 1), (0.99, 1), (1.0, 2), (1.99, 2),
                 (2.0, 3), (3.0, 3), (3.01, 4)]
        for rate, expected in cases:
            self.assertEqual(snow_level(rate), expected, f"snow {rate}")


class LoadRuleTests(SimpleTestCase):
    def test_wind_55_no_travel_any_load(self):
        self.assertEqual(classify(55, 0, 0, 0)["level"], 4)
        self.assertEqual(classify(60, 0, 0, 5000)["level"], 4)

    def test_45_to_54_over_30000_no_travel(self):
        self.assertEqual(classify(45, 0, 0, 30001)["level"], 4)
        self.assertEqual(classify(54, 0, 0, 45000)["level"], 4)

    def test_45_to_54_at_or_under_30000_stays_severe(self):
        self.assertEqual(classify(45, 0, 0, 30000)["level"], 3)
        self.assertEqual(classify(50, 0, 0, 10000)["level"], 3)

    def test_35_to_44_over_40000_becomes_severe(self):
        self.assertEqual(classify(35, 0, 0, 40001)["level"], 3)
        self.assertEqual(classify(44, 0, 0, 80000)["level"], 3)

    def test_35_to_44_at_or_under_40000_stays_high(self):
        self.assertEqual(classify(35, 0, 0, 40000)["level"], 2)
        self.assertEqual(classify(40, 0, 0, 20000)["level"], 2)

    def test_worst_condition_wins(self):
        # Light wind but severe rain.
        result = classify(10, 0.75, 0, 10000)
        self.assertEqual(result["level"], 3)
        self.assertEqual(result["rain_level"], 3)
        # Snow alone can force No Travel.
        self.assertEqual(classify(5, 0, 3.5, 10000)["level"], 4)

    def test_load_rule_does_not_lower_other_risk(self):
        # 35-44 wind + heavy load is Severe, but No Travel rain stays No Travel.
        self.assertEqual(classify(40, 1.5, 0, 50000)["level"], 4)


def summary(no_travel=0, severe=0, high=0, avg=0.0, duration=3600):
    return {
        "no_travel_miles": no_travel,
        "severe_miles": severe,
        "high_miles": high,
        "avg_risk": avg,
        "duration_seconds": duration,
    }


class RecommendationTests(SimpleTestCase):
    def test_fewest_severe_miles_wins_over_speed(self):
        routes = [summary(severe=50, duration=3600), summary(severe=0, duration=7200)]
        self.assertEqual(recommend(routes), 1)

    def test_no_travel_beats_severe(self):
        routes = [summary(no_travel=10, severe=0), summary(no_travel=0, severe=90)]
        self.assertEqual(recommend(routes), 1)

    def test_high_miles_break_severe_tie(self):
        routes = [summary(severe=10, high=80), summary(severe=10, high=20, duration=9999)]
        self.assertEqual(recommend(routes), 1)

    def test_avg_risk_breaks_high_tie(self):
        routes = [summary(severe=10, high=20, avg=1.8), summary(severe=10, high=20, avg=1.2)]
        self.assertEqual(recommend(routes), 1)

    def test_shortest_time_breaks_full_tie(self):
        routes = [summary(severe=10, high=20, avg=1.2, duration=7200),
                  summary(severe=10, high=20, avg=1.2, duration=3600)]
        self.assertEqual(recommend(routes), 1)


class SummarizeTests(SimpleTestCase):
    def test_mile_weighted_summary(self):
        checkpoints = [
            {"segment_miles": 25, "risk": {"level": 0}},
            {"segment_miles": 25, "risk": {"level": 3}},
            {"segment_miles": 10, "risk": {"level": 2}},
            {"segment_miles": 0, "risk": {"level": 4}},
        ]
        result = summarize_route(checkpoints, 7200)
        self.assertEqual(result["severe_miles"], 25)
        self.assertEqual(result["high_miles"], 10)
        self.assertEqual(result["no_travel_miles"], 0)
        self.assertAlmostEqual(result["avg_risk"], (25 * 3 + 10 * 2) / 60, places=3)
        self.assertEqual(result["worst_level"], 4)

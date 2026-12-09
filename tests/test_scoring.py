import sys
import unittest
from pathlib import Path

# app/ importierbar machen, damit die Tests ohne PYTHONPATH laufen
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import scoring
from categories import CATEGORY_KEYS, SCORE_KEYS

REFS = {k: 50.0 for k in CATEGORY_KEYS}


class RadiusTests(unittest.TestCase):
    def test_snaps_to_half_km_steps_within_limits(self):
        self.assertEqual(scoring.snap_radius(1.3), 1.5)
        self.assertEqual(scoring.snap_radius(0.1), 0.5)
        self.assertEqual(scoring.snap_radius(99), 5.0)

    def test_radius_index_matches_radii(self):
        self.assertEqual(scoring.radius_index(0.5), 0)
        self.assertEqual(scoring.radius_index(5), 9)

    def test_area_and_density(self):
        self.assertAlmostEqual(scoring.area_km2(1), 3.14159, places=4)
        self.assertAlmostEqual(scoring.density(314.159, 1), 100, places=2)


class SubscoreTests(unittest.TestCase):
    def test_subscore_range(self):
        self.assertEqual(scoring.subscore(0, 50), 0)
        self.assertEqual(scoring.subscore(50, 50), 100)
        self.assertEqual(scoring.subscore(500, 50), 100)   # über Referenz gekappt
        self.assertEqual(scoring.subscore(10, 0), 0)       # keine Referenz -> 0

    def test_subscore_has_diminishing_returns(self):
        first = scoring.subscore(1, 50) - scoring.subscore(0, 50)
        twentieth = scoring.subscore(20, 50) - scoring.subscore(19, 50)
        self.assertGreater(first, twentieth)

    def test_distance_subscore(self):
        self.assertEqual(scoring.distance_subscore(0, 30), 100)
        self.assertEqual(scoring.distance_subscore(30, 30), 0)
        self.assertEqual(scoring.distance_subscore(80, 30), 0)
        self.assertEqual(scoring.distance_subscore(1, 0), 0)
        self.assertGreater(scoring.distance_subscore(1, 30), scoring.distance_subscore(5, 30))
        self.assertGreater(scoring.distance_subscore(5, 30), scoring.distance_subscore(20, 30))

    def test_subscores_contains_all_attributes(self):
        subs = scoring.subscores({"essen": 50}, REFS, 0, 30)

        self.assertEqual(set(subs), set(SCORE_KEYS))
        self.assertEqual(subs["essen"], 100)
        self.assertEqual(subs["lernen"], 0)
        self.assertEqual(subs["hochschule"], 100)


class WeightTests(unittest.TestCase):
    def test_missing_answers_count_as_medium(self):
        weights = scoring.weights_from_levels({"nachtleben": 2, "kultur": 0})

        self.assertEqual(weights["nachtleben"], 2.0)
        self.assertEqual(weights["kultur"], 0.5)
        self.assertEqual(weights["essen"], 1.0)
        self.assertEqual(set(weights), set(SCORE_KEYS))

    def test_total_score_is_weighted_mean(self):
        self.assertEqual(scoring.total_score({"a": 100, "b": 0}, {"a": 3, "b": 1}), 75)


class ComputeTests(unittest.TestCase):
    def test_all_at_reference_gives_100(self):
        result = scoring.compute({k: 100 for k in CATEGORY_KEYS}, 1.5, REFS, {}, 0, 30)

        self.assertEqual(result["score"], 100)
        self.assertEqual([c["key"] for c in result["categories"]], SCORE_KEYS)

    def test_priority_changes_score(self):
        party = scoring.compute({"nachtleben": 300}, 1.5, REFS, {"nachtleben": 2}, 30, 30)
        no_party = scoring.compute({"nachtleben": 300}, 1.5, REFS, {"nachtleben": 0}, 30, 30)
        uni = scoring.compute({}, 1.5, REFS, {"hochschule": 2}, 0.5, 30)
        no_uni = scoring.compute({}, 1.5, REFS, {"hochschule": 0}, 0.5, 30)

        self.assertGreater(party["score"], no_party["score"])
        self.assertGreater(uni["score"], no_uni["score"])

    def test_contributions_add_up_to_score(self):
        result = scoring.compute({"essen": 20, "alltag": 5}, 1.5, REFS, {"essen": 2}, 4, 30)

        self.assertLess(abs(sum(c["contribution"] for c in result["categories"]) - result["score"]), 1)

    def test_rows_describe_count_and_distance(self):
        result = scoring.compute({"essen": 7}, 1.0, REFS, {"essen": 2}, 1.234, 30)
        rows = {c["key"]: c for c in result["categories"]}

        self.assertEqual(rows["essen"]["kind"], "anzahl")
        self.assertEqual(rows["essen"]["count"], 7)
        self.assertEqual(rows["essen"]["level_label"], "wichtig")
        self.assertEqual(rows["essen"]["weight"], 2.0)
        self.assertEqual(rows["essen"]["density"], round(7 / scoring.area_km2(1.0), 2))
        self.assertEqual(rows["hochschule"]["kind"], "distanz")
        self.assertEqual(rows["hochschule"]["dist_km"], 1.23)
        self.assertEqual(rows["hochschule"]["ref"], 30)


class PercentileTests(unittest.TestCase):
    def test_percentile_value_interpolates_like_numpy(self):
        self.assertEqual(scoring.percentile_value([1, 2, 3, 4, 5], 50), 3)
        self.assertEqual(scoring.percentile_value([5, 1, 3], 0), 1)
        self.assertEqual(scoring.percentile_value([1, 2], 50), 1.5)
        self.assertEqual(scoring.percentile_value([1, 2, 3, 4, 5], 100), 5)

    def test_percentile_counts_strictly_lower_values(self):
        self.assertEqual(scoring.percentile(50, [10, 20, 60, 70]), 50)
        self.assertEqual(scoring.percentile(100, [100, 100]), 0)   # gleich gut zählt nicht als "tiefer"
        self.assertEqual(scoring.percentile(2, [1, 1, 1]), 100)
        self.assertIsNone(scoring.percentile(50, []))

    def test_percentile_rounds_down(self):
        self.assertEqual(scoring.percentile(5, [1, 2, 9]), 66)


class HaversineTests(unittest.TestCase):
    def test_zurich_to_winterthur(self):
        self.assertTrue(19000 < scoring.haversine_m(47.3779, 8.5403, 47.5000, 8.7237) < 20500)

    def test_same_point_is_zero(self):
        self.assertEqual(scoring.haversine_m(47, 8, 47, 8), 0)


if __name__ == "__main__":
    unittest.main()

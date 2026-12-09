import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pymongo.errors import PyMongoError

# app/ importierbar machen, damit die Tests ohne PYTHONPATH laufen
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import server
from categories import CATEGORY_KEYS, SCORE_KEYS

PLZ_DOCS = [
    {"_id": "1233", "name": "Bernex", "canton": "GE"},
    {"_id": "3004", "name": "Bern", "canton": "BE"},
    {"_id": "3005", "name": "Bern", "canton": "BE"},
    {"_id": "8001", "name": "Zürich", "canton": "ZH"},
]

WINTERTHUR = {
    "_id": "8400", "name": "Winterthur", "gemeinde": "Winterthur", "canton": "ZH",
    "lat": 47.5, "lon": 8.73, "center_source": "osm",
    "hochschule": {"name": "ZHAW", "lat": 47.497, "lon": 8.729, "dist": 172},
}


def reference(plz_data=None):
    """Referenzdaten wie aus reference_data(): alle Kategorien Referenz 50, d_ref 30 km."""
    return {
        "refs": [{k: 50 for k in CATEGORY_KEYS} for _ in server.scoring.RADII],
        "percentile": 99,
        "hochschule_ref_km": 30,
        "plz_data": plz_data if plz_data is not None else [([{} for _ in server.scoring.RADII], 50.0)],
        "hochschul_sites": [],
    }


def amenity(id_, category, amenity_, lat, lon, **tags):
    return {"_id": id_, "category": category, "amenity": amenity_,
            "location": {"type": "Point", "coordinates": [lon, lat]}, **tags}


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    @patch("server.plz")
    def test_exact_name_before_prefix_match(self, plz):
        plz.find.return_value = PLZ_DOCS

        response = self.client.get("/api/search?q=bern")

        self.assertEqual([r["plz"] for r in response.json["results"]], ["3004", "3005", "1233"])

    @patch("server.plz")
    def test_ignores_umlauts(self, plz):
        plz.find.return_value = PLZ_DOCS

        response = self.client.get("/api/search?q=Zurich")

        self.assertEqual([r["plz"] for r in response.json["results"]], ["8001"])

    @patch("server.plz")
    def test_digits_search_plz_prefix(self, plz):
        plz.find.return_value.sort.return_value.limit.return_value = PLZ_DOCS[1:3]

        response = self.client.get("/api/search?q=300")

        self.assertEqual([r["plz"] for r in response.json["results"]], ["3004", "3005"])
        self.assertEqual(plz.find.call_args[0][0], {"_id": {"$regex": "^300"}})

    @patch("server.plz")
    def test_short_query_returns_nothing(self, plz):
        response = self.client.get("/api/search?q=b")

        self.assertEqual(response.json, {"results": []})
        plz.find.assert_not_called()

    @patch("server.plz")
    def test_limits_to_eight_results(self, plz):
        plz.find.return_value = [{"_id": str(3000 + i), "name": "Bern", "canton": "BE"} for i in range(12)]

        response = self.client.get("/api/search?q=bern")

        self.assertEqual(len(response.json["results"]), 8)


class PlzTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    @patch("server.plz")
    def test_returns_location(self, plz):
        plz.find_one.return_value = WINTERTHUR

        response = self.client.get("/api/plz/8400")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["label"], "8400 Winterthur")
        self.assertEqual(response.json["canton"], "ZH")
        self.assertNotIn("hochschule", response.json)

    @patch("server.plz")
    def test_rejects_invalid_code(self, plz):
        for code in ["840", "84000", "abcd"]:
            self.assertEqual(self.client.get("/api/plz/" + code).status_code, 400, code)
        plz.find_one.assert_not_called()

    @patch("server.plz")
    def test_unknown_code(self, plz):
        plz.find_one.return_value = None

        response = self.client.get("/api/plz/9999")

        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.json)


class StaticTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    def test_index_serves_frontend(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"StudiScore", response.data)
        response.close()

    def test_categories(self):
        response = self.client.get("/api/categories")

        self.assertEqual([c["key"] for c in response.json["categories"]], CATEGORY_KEYS)
        self.assertEqual([a["key"] for a in response.json["attributes"]], SCORE_KEYS)
        self.assertEqual(response.json["radius"], {"min": 0.5, "max": 5.0, "default": 1.5})

    @patch("server.plz")
    def test_database_down_returns_503(self, plz):
        plz.find_one.side_effect = PyMongoError("down")

        response = self.client.get("/api/plz/8400")

        self.assertEqual(response.status_code, 503)
        self.assertIn("error", response.json)


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    def post(self, data, doc=WINTERTHUR, ref=None, counts=None):
        with (
            patch("server.plz") as plz,
            patch("server.reference_data", return_value=ref or reference()),
            patch("server.count_by_category", return_value=counts or {k: 50 for k in CATEGORY_KEYS}) as count,
        ):
            plz.find_one.return_value = doc
            response = self.client.post("/api/score", data=data)
        return response, count

    def test_scores_plz(self):
        response, count = self.post({"plz": "8400", "radius": "1.5"})

        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertEqual(data["location"]["label"], "8400 Winterthur")
        self.assertEqual(data["radius"], 1.5)
        self.assertEqual(data["total_pois"], 50 * len(CATEGORY_KEYS))
        self.assertEqual(data["nearest_hochschule"]["name"], "ZHAW")
        self.assertEqual(len(data["categories"]), len(SCORE_KEYS))
        self.assertEqual(data["n_plz"], 1)
        self.assertEqual(data["percentile"], 100)   # einzige Vergleichs-PLZ hat 0 Orte
        count.assert_called_once_with(47.5, 8.73, 1.5)

    def test_radius_is_snapped(self):
        response, count = self.post({"plz": "8400", "radius": "1.3"})

        self.assertEqual(response.json["radius"], 1.5)
        count.assert_called_once_with(47.5, 8.73, 1.5)

    def test_levels_are_clamped_and_defaulted(self):
        response, _ = self.post({"plz": "8400", "w_essen": "7", "w_kultur": "-3", "w_lernen": "abc"})
        rows = {c["key"]: c for c in response.json["categories"]}

        self.assertEqual(rows["essen"]["level"], 2)
        self.assertEqual(rows["kultur"]["level"], 0)
        self.assertEqual(rows["lernen"]["level"], 1)
        self.assertEqual(rows["alltag"]["level"], 1)

    def test_priorities_change_score(self):
        counts = {k: 0 for k in CATEGORY_KEYS} | {"nachtleben": 50}
        high, _ = self.post({"plz": "8400", "w_nachtleben": "2"}, counts=counts)
        low, _ = self.post({"plz": "8400", "w_nachtleben": "0"}, counts=counts)

        self.assertGreater(high.json["score"], low.json["score"])

    def test_percentile_against_all_plz(self):
        empty = [{} for _ in server.scoring.RADII]
        full = [{k: 50 for k in CATEGORY_KEYS} for _ in server.scoring.RADII]
        ref = reference(plz_data=[(empty, 50.0), (empty, 50.0), (full, 0.0), (full, 0.0)])

        response, _ = self.post({"plz": "8400"}, ref=ref, counts={k: 50 for k in CATEGORY_KEYS})

        self.assertEqual(response.json["percentile"], 50)

    def test_invalid_input(self):
        for data in [{"plz": "84"}, {"plz": "8400", "radius": "abc"}, {"plz": "8400", "radius": "nan"}, {}]:
            response, count = self.post(data)
            self.assertEqual(response.status_code, 400, data)
            count.assert_not_called()

    def test_unknown_plz(self):
        response, _ = self.post({"plz": "9999"}, doc=None)

        self.assertEqual(response.status_code, 404)

    def test_address_needs_label_and_valid_coordinates(self):
        for data in [
            {"center_lat": "47.5", "center_lon": "8.7"},
            {"center_lat": "999", "center_lon": "8.7", "location_label": "X"},
            {"center_lat": "x", "center_lon": "8.7", "location_label": "X"},
        ]:
            response, _ = self.post(data)
            self.assertEqual(response.status_code, 400, data)

    def test_missing_reference_data(self):
        with patch("server.plz") as plz, patch("server.reference_data", return_value=None):
            plz.find_one.return_value = WINTERTHUR
            response = self.client.post("/api/score", data={"plz": "8400"})

        self.assertEqual(response.status_code, 503)

    def test_plz_without_hochschule(self):
        response, _ = self.post({"plz": "8400"}, doc={**WINTERTHUR, "hochschule": None})

        self.assertEqual(response.status_code, 503)

    def test_address_without_hochschul_sites(self):
        with patch("server.hochschulen.nearest", return_value=None):
            response, _ = self.post({"center_lat": "47.5", "center_lon": "8.7", "location_label": "X"})

        self.assertEqual(response.status_code, 503)


class PoiTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    @patch("server.amenities")
    def test_returns_pois_sorted_by_distance(self, amenities):
        amenities.find.return_value = [
            amenity(1, "essen", "cafe", 47.51, 8.73, name="Weit", street="Weg", housenumber="2",
                    opening_hours="Mo-Fr", website="https://x.ch"),
            amenity(2, "alltag", "atm", 47.5001, 8.73),
        ]

        response = self.client.get("/api/pois?lat=47.5&lon=8.73&radius=2")

        self.assertEqual(response.json["count"], 2)
        far, near = response.json["pois"][1], response.json["pois"][0]
        self.assertEqual(near["id"], 2)
        self.assertIsNone(near["name"])
        self.assertIsNone(near["street"])
        self.assertEqual(far["street"], "Weg 2")
        self.assertEqual(far["opening_hours"], "Mo-Fr")
        self.assertEqual((far["lat"], far["lon"]), (47.51, 8.73))
        self.assertGreater(far["dist"], near["dist"])
        query = amenities.find.call_args[0][0]
        self.assertAlmostEqual(query["location"]["$geoWithin"]["$centerSphere"][1], 2 / server.scoring.EARTH_RADIUS_KM)
        self.assertEqual(query["location"]["$geoWithin"]["$centerSphere"][0], [8.73, 47.5])

    @patch("server.amenities")
    def test_category_filter_ignores_unknown_keys(self, amenities):
        amenities.find.return_value = []

        self.client.get("/api/pois?lat=47.5&lon=8.73&categories=essen,hack,lernen")

        self.assertEqual(amenities.find.call_args[0][0]["category"], {"$in": ["essen", "lernen"]})

    @patch("server.amenities")
    def test_requires_coordinates_and_valid_radius(self, amenities):
        for query in ["lon=8", "lat=47", "lat=a&lon=8", "lat=47&lon=8&radius=x"]:
            self.assertEqual(self.client.get("/api/pois?" + query).status_code, 400, query)
        amenities.find.assert_not_called()


class CountTests(unittest.TestCase):
    @patch("server.amenities")
    def test_counts_all_categories(self, amenities):
        amenities.aggregate.return_value = [{"_id": "essen", "n": 12}, {"_id": "lernen", "n": 3}]

        counts = server.count_by_category(47.5, 8.73, 1.5)

        self.assertEqual(counts, {k: 0 for k in CATEGORY_KEYS} | {"essen": 12, "lernen": 3})
        pipeline = amenities.aggregate.call_args[0][0]
        self.assertEqual(pipeline[1], {"$group": {"_id": "$category", "n": {"$sum": 1}}})


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    @patch("server.amenities")
    def test_pois_rejects_invalid_coordinates(self, amenities):
        for query in ["lat=nan&lon=8", "lat=999&lon=8", "lat=47&lon=inf"]:
            response = self.client.get("/api/pois?" + query)
            self.assertEqual(response.status_code, 400, query)
        amenities.find.assert_not_called()

    def test_rejects_non_finite_radius(self):
        self.assertIsNone(server.parse_radius("inf"))
        self.assertIsNone(server.parse_radius("nan"))
        self.assertEqual(server.parse_radius("1.3"), 1.5)

    def test_unknown_api_route_returns_json(self):
        response = self.client.get("/api/does-not-exist")

        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.json)

    def test_unknown_page_returns_html_404(self):
        response = self.client.get("/gibt-es-nicht")

        self.assertEqual(response.status_code, 404)
        self.assertIsNone(response.json)


class ReferenceCacheTests(unittest.TestCase):
    def tearDown(self):
        server._ref_cache.clear()

    def test_failed_load_leaves_cache_empty(self):
        server._ref_cache.clear()
        meta = MagicMock()
        meta.find_one.return_value = {"refs": [], "percentile": 99, "hochschule_ref_km": 30}
        plz = MagicMock()
        plz.find.return_value = [{"counts": [], "hochschule": None}]   # kaputtes PLZ-Dokument

        with patch("server.meta", meta), patch("server.plz", plz), self.assertRaises(TypeError):
            server.reference_data()

        self.assertEqual(server._ref_cache, {})

    def test_loads_once_and_caches(self):
        server._ref_cache.clear()
        meta = MagicMock()
        meta.find_one.return_value = {"refs": [{"essen": 5}], "percentile": 99, "hochschule_ref_km": 30}
        plz = MagicMock()
        plz.find.return_value = [{"counts": [{"essen": 1}], "hochschule": {"dist": 2500}}]
        amenities = MagicMock()
        amenities.find.return_value = [
            amenity(1, "lernen", "college", 47.5, 8.73, name="ZHAW"),
            amenity(2, "lernen", "library", 47.4, 8.5, name="Gemeindebibliothek"),
        ]

        with patch("server.meta", meta), patch("server.plz", plz), patch("server.amenities", amenities):
            first = server.reference_data()
            second = server.reference_data()

        self.assertIs(first, second)
        meta.find_one.assert_called_once()
        self.assertEqual(first["plz_data"], [([{"essen": 1}], 2.5)])
        self.assertEqual([s["name"] for s in first["hochschul_sites"]], ["ZHAW"])

    def test_missing_or_outdated_import_returns_none(self):
        for doc in [None, {"refs": [], "percentile": 99}]:   # ohne Import bzw. Import vor "Nähe Hochschule"
            server._ref_cache.clear()
            with patch("server.meta") as meta:
                meta.find_one.return_value = doc
                self.assertIsNone(server.reference_data(), doc)
            self.assertEqual(server._ref_cache, {})


if __name__ == "__main__":
    unittest.main()

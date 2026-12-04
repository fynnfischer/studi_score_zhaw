import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# app/ importierbar machen, damit die Tests ohne PYTHONPATH laufen
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import server

PLZ_DOCS = [
    {"_id": "1233", "name": "Bernex", "canton": "GE"},
    {"_id": "3004", "name": "Bern", "canton": "BE"},
    {"_id": "3005", "name": "Bern", "canton": "BE"},
    {"_id": "8001", "name": "Zürich", "canton": "ZH"},
]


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


if __name__ == "__main__":
    unittest.main()

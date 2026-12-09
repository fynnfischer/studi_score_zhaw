import io
import json
import sys
import unittest
from pathlib import Path
from urllib.error import URLError
from unittest.mock import patch

# app/ importierbar machen, damit die Tests ohne PYTHONPATH laufen
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import server
from categories import CATEGORY_KEYS


class GeocodeTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    @patch("server.urlopen")
    def test_returns_clean_address_results(self, urlopen):
        payload = {
            "results": [
                {"attrs": {"label": "Bahnhofstrasse 1 <b>8001 Zürich</b>", "lat": 47.36, "lon": 8.54}},
                {"attrs": {"label": "Invalid", "lat": "bad", "lon": 8.54}},
                None,
            ]
        }
        urlopen.return_value = io.BytesIO(json.dumps(payload).encode())

        response = self.client.get("/api/geocode?q=Bahnhofstrasse")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["results"], [{
            "label": "Bahnhofstrasse 1 8001 Zürich",
            "name": "Bahnhofstrasse 1 8001 Zürich",
            "lat": 47.36,
            "lon": 8.54,
            "source": "geo.admin.ch",
        }])

    @patch("server.urlopen")
    def test_skips_unusable_results(self, urlopen):
        payload = {
            "results": [
                {"attrs": {"label": "<b></b>", "lat": 47.36, "lon": 8.54}},             # leer nach Tag-Entfernung
                {"attrs": {"label": "Nirgendwo", "lat": 999, "lon": 8.54}},             # ungültige Koordinate
                {"attrs": {"label": 42, "lat": 47.36, "lon": 8.54}},                    # Label kein Text
                {"attrs": {"label": "Rue d&#39;Italie 1 <b>1204 Genève</b>", "lat": 46.2, "lon": 6.15}},
            ]
        }
        urlopen.return_value = io.BytesIO(json.dumps(payload).encode())

        response = self.client.get("/api/geocode?q=Rue d'Italie")

        self.assertEqual([r["label"] for r in response.json["results"]], ["Rue d'Italie 1 1204 Genève"])

    @patch("server.urlopen")
    def test_reports_unexpected_provider_response(self, urlopen):
        urlopen.return_value = io.BytesIO(json.dumps(["kein", "dict"]).encode())

        response = self.client.get("/api/geocode?q=Bahnhofstrasse")

        self.assertEqual(response.status_code, 502)

    @patch("server.urlopen")
    def test_rejects_short_queries_without_calling_provider(self, urlopen):
        response = self.client.get("/api/geocode?q=ab")

        self.assertEqual(response.status_code, 400)
        urlopen.assert_not_called()

    @patch("server.urlopen", side_effect=URLError("offline"))
    def test_reports_provider_failure(self, _urlopen):
        response = self.client.get("/api/geocode?q=Bahnhofstrasse")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json, {"error": "Adresssuche momentan nicht verfügbar"})

    def test_scores_around_address_coordinates(self):
        lat, lon = 47.3673, 8.5399
        location_label = "Bahnhofstrasse 1 8001 Zürich"
        counts = {key: 10 for key in CATEGORY_KEYS}
        nearest = {"name": "Universität Zürich", "dist": 1250}
        ref = {
            "refs": [{key: 50 for key in CATEGORY_KEYS} for _ in server.scoring.RADII],
            "percentile": 99,
            "hochschule_ref_km": 30,
            "plz_data": [([{} for _ in server.scoring.RADII], 1.0)],
            "hochschul_sites": [],
        }
        with (
            patch("server.reference_data", return_value=ref),
            patch("server.count_by_category", return_value=counts) as count_by_category,
            patch("server.hochschulen.nearest", return_value=nearest) as find_nearest,
        ):
            response = self.client.post("/api/score", data={
                "center_lat": str(lat),
                "center_lon": str(lon),
                "location_label": location_label,
                "radius": "1.5",
            })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["location"]["label"], location_label)
        self.assertEqual(response.json["location"]["center_source"], "address")
        self.assertEqual(response.json["nearest_hochschule"], nearest)
        count_by_category.assert_called_once_with(lat, lon, 1.5)
        find_nearest.assert_called_once_with(lat, lon, [])


if __name__ == "__main__":
    unittest.main()

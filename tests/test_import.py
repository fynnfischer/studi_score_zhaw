import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

# app/ importierbar machen, damit die Tests ohne PYTHONPATH laufen
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import import_osm
import import_plz
from categories import CATEGORY_KEYS
from scoring import RADII

COURSE_NODES = [
    {"id": "29455086", "lat": "47.4987786", "lon": "8.7261242", "amenity": "cinema", "name": "Kiwi",
     "street": "Neumarkt", "housenumber": "13", "postcode": "8400", "wheelchair": "limited", "fixme": "x"},
    {"id": "1", "lat": "47.0", "lon": "8.0", "amenity": "parking"},        # keine StudiScore-Kategorie
    {"id": "2", "lat": "kaputt", "lon": "8.0", "amenity": "cafe"},          # ungültige Koordinate
    {"id": "3", "lon": "8.0", "amenity": "cafe"},                           # lat fehlt
    {"id": "4", "lat": "46.9", "lon": "7.4", "amenity": "atm"},            # ohne Name
]

CSV_HEADER = "Ortschaftsname;PLZ4;Zusatzziffer;Gemeindename;BFS-Nr;Kantonskürzel;Adressenanteil;E;N;Sprache\n"
CSV_ROWS = [
    "Winterthur;8400;0;Winterthur;230;ZH;95.5 %;8.7241;47.4996;de\n",
    "Winterthur;8400;0;Wiesendangen;298;ZH;4.5 %;8.78;47.52;de\n",        # kleinerer Anteil -> ignoriert
    "Scuol;7550;0;Scuol;3762;GR;100 %;10.30;46.79;rm\n",
]


def silent():
    return contextlib.redirect_stdout(io.StringIO())


class LoadNodesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_course_format_json(self):
        path = self.dir / "osm-output.json"
        path.write_text(json.dumps({"nodes": COURSE_NODES}))

        self.assertEqual(import_osm.load_nodes(path), COURSE_NODES)

    def test_course_format_zip(self):
        path = self.dir / "osm-output-json.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("osm-output.json", json.dumps({"nodes": COURSE_NODES}))

        self.assertEqual(import_osm.load_nodes(path), COURSE_NODES)

    def test_overpass_format_is_flattened(self):
        path = self.dir / "overpass.json"
        path.write_text(json.dumps({"elements": [
            {"id": 7, "lat": 47.1, "lon": 8.1, "tags": {"amenity": "bar", "addr:street": "Gasse", "name": "X"}},
        ]}))

        self.assertEqual(import_osm.load_nodes(path),
                         [{"amenity": "bar", "street": "Gasse", "name": "X", "id": 7, "lat": 47.1, "lon": 8.1}])


class ToDocumentTests(unittest.TestCase):
    def test_relevant_node(self):
        doc = import_osm.to_document(COURSE_NODES[0])

        self.assertEqual(doc["_id"], 29455086)
        self.assertEqual(doc["category"], "kultur")
        self.assertEqual(doc["location"], {"type": "Point", "coordinates": [8.7261242, 47.4987786]})
        self.assertEqual(doc["postcode"], "8400")
        self.assertEqual(doc["wheelchair"], "limited")
        self.assertNotIn("fixme", doc)   # nur EXTRA_TAGS werden übernommen

    def test_skips_irrelevant_or_broken_nodes(self):
        for node in COURSE_NODES[1:4]:
            self.assertIsNone(import_osm.to_document(node), node)

    def test_name_may_be_missing(self):
        self.assertIsNone(import_osm.to_document(COURSE_NODES[4])["name"])


class ImportOsmMainTests(unittest.TestCase):
    def test_imports_relevant_nodes_and_creates_indexes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "osm-output.json"
            path.write_text(json.dumps({"nodes": COURSE_NODES}))
            with patch("import_osm.amenities") as amenities, patch.object(sys, "argv", ["x", str(path)]), silent():
                amenities.aggregate.return_value = [{"_id": "kultur", "n": 1}, {"_id": "alltag", "n": 1}]
                amenities.count_documents.return_value = 2
                import_osm.main()

        amenities.drop.assert_called_once()
        inserted = [d["_id"] for call in amenities.insert_many.call_args_list for d in call[0][0]]
        self.assertEqual(inserted, [29455086, 4])
        indexes = [call[0][0] for call in amenities.create_index.call_args_list]
        self.assertIn([("location", "2dsphere")], indexes)

    def test_missing_dataset(self):
        with (
            patch.object(import_osm, "DEFAULT_FILES", [Path("/gibt/es/nicht.zip")]),
            patch.object(sys, "argv", ["x"]),
            patch("import_osm.amenities") as amenities,
            self.assertRaises(SystemExit),
        ):
            import_osm.main()
        amenities.drop.assert_not_called()


class ReadOrtschaftenTests(unittest.TestCase):
    def test_keeps_row_with_largest_address_share(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plz.csv.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("plz.csv", ("﻿" + CSV_HEADER + "".join(CSV_ROWS)).encode("utf-8"))
            with patch.object(import_plz, "CSV_ZIP", path), patch("import_plz.urllib.request.urlretrieve") as download:
                rows = import_plz.read_ortschaften()

        download.assert_not_called()
        self.assertEqual([(r["PLZ4"], r["Gemeindename"]) for r in rows], [("8400", "Winterthur"), ("7550", "Scuol")])

    def test_downloads_when_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plz.csv.zip"

            def fake_download(url, target):
                with zipfile.ZipFile(target, "w") as z:
                    z.writestr("plz.csv", CSV_HEADER + CSV_ROWS[2])

            with (
                patch.object(import_plz, "CSV_ZIP", path),
                patch.object(import_plz, "DATA_DIR", Path(tmp)),
                patch("import_plz.urllib.request.urlretrieve", side_effect=fake_download) as download,
                silent(),
            ):
                rows = import_plz.read_ortschaften()

        download.assert_called_once_with(import_plz.CSV_URL, path)
        self.assertEqual([r["PLZ4"] for r in rows], ["7550"])


class CenterTests(unittest.TestCase):
    def points(self, coords):
        return [{"location": {"coordinates": c}} for c in coords]

    @patch("import_plz.amenities")
    def test_median_of_tagged_pois(self, amenities):
        amenities.find.return_value = self.points([[8.72, 47.50], [8.73, 47.51], [8.74, 47.49],
                                                   [8.725, 47.50], [8.735, 47.50]])

        self.assertEqual(import_plz.center_for("8400", 47.4996, 8.7241), (47.50, 8.73, "osm"))

    @patch("import_plz.amenities")
    def test_too_few_pois_uses_swisstopo(self, amenities):
        amenities.find.return_value = self.points([[8.72, 47.50]] * 4)

        self.assertEqual(import_plz.center_for("8400", 47.4996, 8.7241), (47.4996, 8.7241, "swisstopo"))

    @patch("import_plz.amenities")
    def test_far_median_uses_swisstopo(self, amenities):
        amenities.find.return_value = self.points([[9.5, 47.0]] * 5)   # PLZ-Tag falsch -> weit weg

        self.assertEqual(import_plz.center_for("8400", 47.4996, 8.7241), (47.4996, 8.7241, "swisstopo"))


class CountsPerRadiusTests(unittest.TestCase):
    @patch("import_plz.amenities")
    def test_rings_are_cumulated(self, amenities):
        amenities.aggregate.return_value = [
            {"_id": {"cat": "essen", "ring": 1}, "n": 3},
            {"_id": {"cat": "essen", "ring": 3.0}, "n": 2},
            {"_id": {"cat": "lernen", "ring": 10}, "n": 1},
        ]

        counts = import_plz.counts_per_radius(47.5, 8.73)

        self.assertEqual(len(counts), len(RADII))
        self.assertEqual([c["essen"] for c in counts], [3, 3, 5, 5, 5, 5, 5, 5, 5, 5])
        self.assertEqual([c["lernen"] for c in counts], [0] * 9 + [1])
        self.assertEqual(set(counts[0]), set(CATEGORY_KEYS))
        geo_near = amenities.aggregate.call_args[0][0][0]["$geoNear"]
        self.assertEqual(geo_near["near"]["coordinates"], [8.73, 47.5])
        self.assertEqual(geo_near["maxDistance"], 5000)


class ImportPlzMainTests(unittest.TestCase):
    ROWS = [
        {"PLZ4": "8400", "Ortschaftsname": "Winterthur", "Gemeindename": "Winterthur", "Kantonskürzel": "ZH",
         "N": "47.4996", "E": "8.7241"},
        {"PLZ4": "7550", "Ortschaftsname": "Scuol", "Gemeindename": "Scuol", "Kantonskürzel": "GR",
         "N": "46.79", "E": "10.30"},
    ]
    ZHAW = {"_id": 1, "name": "ZHAW", "amenity": "college", "location": {"coordinates": [8.729, 47.497]}}

    def run_main(self, amenity_count=10, sites=None):
        amenities = MagicMock()
        amenities.count_documents.return_value = amenity_count
        # center_for (postcode-Abfrage) findet nichts -> swisstopo-Punkt; hochschul_sites findet die ZHAW
        amenities.find.side_effect = lambda query, *_: ([self.ZHAW] if sites is None else sites) if "amenity" in query else []
        counts = [{k: 1 for k in CATEGORY_KEYS} for _ in RADII]
        with (
            patch("import_plz.amenities", amenities),
            patch("import_plz.plz") as plz,
            patch("import_plz.meta") as meta,
            patch("import_plz.read_ortschaften", return_value=self.ROWS),
            patch("import_plz.counts_per_radius", return_value=counts),
            silent(),
        ):
            import_plz.main()
        return plz, meta

    def test_writes_plz_and_reference_values(self):
        plz, meta = self.run_main()

        docs = plz.insert_many.call_args[0][0]
        self.assertEqual([d["_id"] for d in docs], ["8400", "7550"])
        self.assertEqual(docs[0]["center_source"], "swisstopo")
        self.assertEqual(docs[0]["hochschule"]["name"], "ZHAW")
        self.assertGreater(docs[1]["hochschule"]["dist"], docs[0]["hochschule"]["dist"])
        ref = meta.replace_one.call_args[0][1]
        self.assertEqual(ref["percentile"], 99)
        self.assertEqual(len(ref["refs"]), len(RADII))
        self.assertEqual(ref["refs"][0]["essen"], 1)
        self.assertGreater(ref["hochschule_ref_km"], 0)

    def test_requires_osm_import_first(self):
        with self.assertRaises(SystemExit):
            self.run_main(amenity_count=0)

    def test_requires_hochschulen(self):
        with self.assertRaises(SystemExit):
            self.run_main(sites=[])


if __name__ == "__main__":
    unittest.main()

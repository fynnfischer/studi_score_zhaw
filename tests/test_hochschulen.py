import sys
import unittest
from pathlib import Path

# app/ importierbar machen, damit die Tests ohne PYTHONPATH laufen
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import hochschulen


class HostTests(unittest.TestCase):
    def test_extracts_host(self):
        self.assertEqual(hochschulen.host("https://www.iee.unibe.ch/x"), "www.iee.unibe.ch")
        self.assertEqual(hochschulen.host("library.epfl.ch/path"), "library.epfl.ch")
        self.assertEqual(hochschulen.host("HTTP://ZHAW.CH:8080?q=1"), "zhaw.ch")

    def test_empty_url(self):
        self.assertEqual(hochschulen.host(None), "")
        self.assertEqual(hochschulen.host(""), "")


class InstitutionTests(unittest.TestCase):
    def test_recognises_by_domain(self):
        cases = [
            ({"name": "Geographisches Institut", "website": "https://www.geography.unibe.ch/"}, "Universität Bern"),
            ({"name": "Bibliothèque de l'EPFL", "website": "https://library.epfl.ch"}, "ETH Lausanne (EPFL)"),
            ({"name": "europa", "website": "europa.unibas.ch"}, "Universität Basel"),
            ({"name": "Gebäude", "contact:website": "https://www.hkb.bfh.ch"}, "Berner Fachhochschule (BFH)"),
        ]
        for doc, expected in cases:
            self.assertEqual(hochschulen.institution(doc), expected, doc)

    def test_domain_must_match_whole_label(self):
        # "notost.ch" darf nicht als ost.ch erkannt werden
        self.assertIsNone(hochschulen.institution({"name": "Bibliothek", "website": "https://notost.ch"}))

    def test_recognises_by_name_or_operator(self):
        cases = [
            ({"name": "Settore B", "operator": "SUPSI"}, "Fachhochschule der italienischen Schweiz (SUPSI)"),
            ({"name": "ZHAW School of Engineering"}, "ZHAW"),
            ({"name": "IDSIA USI-SUPSI"}, "Universität der italienischen Schweiz (USI)"),
            ({"name": "ETH Hauptgebäude"}, "ETH Zürich"),
            ({"name": "Haute école de gestion de Genève"}, "Fachhochschule Westschweiz (HES-SO)"),
        ]
        for doc, expected in cases:
            self.assertEqual(hochschulen.institution(doc), expected, doc)

    def test_short_codes_are_case_sensitive(self):
        # "eth"/"ost" als normales Wort ist keine Hochschule
        self.assertIsNone(hochschulen.institution({"name": "Bibliothek Ost"}))
        self.assertIsNone(hochschulen.institution({"name": "Café eth"}))

    def test_exclusions(self):
        for doc in [
            {"name": "Volkshochschule"},
            {"name": "Gemeindebibliothek Uster"},
            {"name": "Haute école de croupier"},
            {"name": "Bibliothek Tibet-Institut", "operator": "Universität Zürich"},
            {"name": "medienverbund.phsg - Regionales Didaktisches Zentrum Sargans",
             "contact:website": "https://www.phsg.ch/de/rdz"},
            {},
        ]:
            self.assertIsNone(hochschulen.institution(doc), doc)

    def test_exclusion_only_applies_to_matching_entries(self):
        doc = {"name": "medienverbund.phsg", "website": "https://www.phsg.ch/"}
        self.assertEqual(hochschulen.institution(doc), "Pädagogische Hochschule St. Gallen")


class SiteTests(unittest.TestCase):
    def test_builds_site_from_document(self):
        doc = {
            "name": "ZHAW Gebäude TH", "name:de": "ZHAW TH", "amenity": "college",
            "location": {"type": "Point", "coordinates": [8.73, 47.50]},
            "street": "Technikumstrasse", "housenumber": "9", "city": "Winterthur",
            "contact:website": "https://www.zhaw.ch",
        }

        self.assertEqual(hochschulen.site(doc), {
            "name": "ZHAW",
            "standort": "ZHAW TH",
            "amenity": "college",
            "lat": 47.50,
            "lon": 8.73,
            "street": "Technikumstrasse 9",
            "city": "Winterthur",
            "website": "https://www.zhaw.ch",
        })

    def test_optional_fields_missing(self):
        doc = {"name": "ZHAW", "amenity": "college", "location": {"coordinates": [8.7, 47.5]}}
        site = hochschulen.site(doc)

        self.assertEqual(site["standort"], "ZHAW")
        self.assertIsNone(site["street"])
        self.assertIsNone(site["website"])

    def test_no_site_without_institution(self):
        doc = {"name": "Gemeindebibliothek", "amenity": "library", "location": {"coordinates": [8.7, 47.5]}}
        self.assertIsNone(hochschulen.site(doc))


class NearestTests(unittest.TestCase):
    def test_returns_closest_copy_with_distance(self):
        sites = [{"name": "A", "lat": 47.0, "lon": 8.0}, {"name": "B", "lat": 47.5, "lon": 8.7}]

        nearest = hochschulen.nearest(47.49, 8.72, sites)

        self.assertEqual(nearest["name"], "B")
        self.assertIsInstance(nearest["dist"], int)
        self.assertNotIn("dist", sites[1])   # Original bleibt unverändert

    def test_empty_sites(self):
        self.assertIsNone(hochschulen.nearest(0, 0, []))


if __name__ == "__main__":
    unittest.main()

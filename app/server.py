"""StudiScore Flask-Server.

Start:  uv run python app/server.py   ->  http://127.0.0.1:5000/

Liefert das Frontend aus static/ und JSON-APIs (immer dict, nie Liste – siehe Slides SW 3).
"""

import html
import json
import math
import os
import re
import unicodedata
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import Flask, request
from pymongo.errors import PyMongoError

import hochschulen
import scoring
from categories import CATEGORIES, CATEGORY_KEYS, SCORE_ATTRIBUTES, SCORE_KEYS
from db import amenities, meta, plz

app = Flask(__name__)

RADIUS_MIN, RADIUS_MAX = scoring.RADII[0], scoring.RADII[-1]
PLZ_RE = re.compile(r"^\d{4}$")
GEOADMIN_SEARCH_URL = "https://api3.geo.admin.ch/rest/services/api/SearchServer"


# ---------- Hilfsfunktionen ----------

def error(message, status):
    return {"error": message}, status


def parse_radius(value):
    """Radius in km aus Request lesen und auf 0.5-km-Stufen zwischen 0.5 und 5 km runden."""
    try:
        radius = float(value)
    except (TypeError, ValueError):
        return None
    return scoring.snap_radius(radius) if math.isfinite(radius) else None


def valid_coords(lat, lon):
    return math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180


def normalize(text):
    """Für die Ortssuche: klein, ohne Akzente/Umlaute ("Zürich" -> "zurich")."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def location_doc(doc):
    return {
        "plz": doc["_id"],
        "name": doc["name"],
        "label": f'{doc["_id"]} {doc["name"]}',
        "gemeinde": doc["gemeinde"],
        "canton": doc["canton"],
        "lat": doc["lat"],
        "lon": doc["lon"],
        "center_source": doc["center_source"],
    }


def geo_filter(lat, lon, radius_km):
    # $centerSphere erwartet [lon, lat] und den Radius in Radiant
    return {"location": {"$geoWithin": {"$centerSphere": [[lon, lat], radius_km / scoring.EARTH_RADIUS_KM]}}}


def count_by_category(lat, lon, radius_km):
    counts = {k: 0 for k in CATEGORY_KEYS}
    pipeline = [{"$match": geo_filter(lat, lon, radius_km)},
                {"$group": {"_id": "$category", "n": {"$sum": 1}}}]
    for row in amenities.aggregate(pipeline):
        counts[row["_id"]] = row["n"]
    return counts


_ref_cache = {}


def reference_data():
    """Referenzwerte + Zählwerte aller PLZ (einmal laden, ändern sich nur beim Import).

    Erst vollständig in ein lokales dict laden, dann in den Cache übernehmen: bricht das Laden ab,
    bleibt der Cache leer und der nächste Request versucht es erneut.
    """
    if not _ref_cache:
        doc = meta.find_one({"_id": "refs"})
        if doc is None:
            return None
        if "hochschule_ref_km" not in doc:
            return None                               # Import vor "Nähe Hochschule" -> neu importieren
        loaded = {
            "refs": doc["refs"],                      # Liste parallel zu RADII
            "percentile": doc["percentile"],
            "hochschule_ref_km": doc["hochschule_ref_km"],
            # pro PLZ: Anzahl je Radius + Distanz zur nächsten Hochschule (km) -> Rang-Vergleich
            "plz_data": [(d["counts"], d["hochschule"]["dist"] / 1000)
                         for d in plz.find({}, {"counts": 1, "hochschule.dist": 1})],
            "hochschul_sites": [],
        }
        for candidate in amenities.find({"amenity": {"$in": hochschulen.CANDIDATE_AMENITIES}}):
            site = hochschulen.site(candidate)
            if site is not None:
                loaded["hochschul_sites"].append(site)
        _ref_cache.update(loaded)
    return _ref_cache


def geocode_address(query):
    params = urlencode({
        "searchText": query,
        "type": "locations",
        "origins": "address",
        "limit": 5,
    })
    req = Request(f"{GEOADMIN_SEARCH_URL}?{params}", headers={"User-Agent": "StudiScore/0.1"})
    with urlopen(req, timeout=5) as response:
        payload = json.load(response)

    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Unexpected geo.admin.ch response")

    results = []
    for result in payload["results"]:
        if not isinstance(result, dict):
            continue
        attrs = result.get("attrs")
        if not isinstance(attrs, dict) or not isinstance(attrs.get("label"), str):
            continue
        try:
            lat, lon = float(attrs["lat"]), float(attrs["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not valid_coords(lat, lon):
            continue
        label = re.sub(r"<[^>]*>", "", attrs["label"]).strip()
        label = html.unescape(label)
        if label:
            results.append({"label": label, "name": label, "lat": lat, "lon": lon, "source": "geo.admin.ch"})
    return results


@app.errorhandler(PyMongoError)
def db_error(e):
    app.logger.error("MongoDB-Fehler: %s", e)
    return error("Datenbank nicht erreichbar (läuft mongod?)", 503)


# ---------- Routen ----------

@app.errorhandler(404)
def not_found(e):
    # API-Clients erwarten JSON, nicht die HTML-Fehlerseite von Flask
    if request.path.startswith("/api/"):
        return error("Unbekannte API-Route", 404)
    return e


@app.route("/")
def index():
    return app.send_static_file("index.html")


@app.route("/api/categories")
def get_categories():
    # categories: 6 POI-Kategorien (Karte, Legende); attributes: alle 7 Score-Attribute (Fragen, Radar)
    return {"categories": CATEGORIES, "attributes": SCORE_ATTRIBUTES,
            "radius": {"min": RADIUS_MIN, "max": RADIUS_MAX, "default": 1.5}}


@app.route("/api/plz/<code>")
def get_plz(code):
    if not PLZ_RE.match(code):
        return error("PLZ muss 4-stellig sein", 400)
    doc = plz.find_one({"_id": code})
    if doc is None:
        return error(f"PLZ {code} nicht gefunden", 404)
    return location_doc(doc)


@app.route("/api/search")
def search_plz():
    """Autocomplete: PLZ-Anfang oder Ortsname, max. 8 Treffer.

    Ortsname: exakte Treffer vor Präfix-Treffern ("Bern" -> 3004 Bern vor 1233 Bernex),
    Gross-/Kleinschreibung und Umlaute egal ("zurich" findet Zürich).
    """
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return {"results": []}
    if q.isdigit():
        cursor = plz.find({"_id": {"$regex": "^" + q}}, {"name": 1, "canton": 1}).sort("_id", 1).limit(8)
        docs = list(cursor)
    else:
        # ~3'200 PLZ: in Python filtern, weil $regex weder Umlaute noch Akzente ignoriert
        nq = normalize(q)
        matches = []
        for d in plz.find({}, {"name": 1, "canton": 1}):
            name = normalize(d["name"])
            if name.startswith(nq):
                matches.append((name != nq, d["_id"], d))
        docs = [d for _, _, d in sorted(matches, key=lambda m: m[:2])[:8]]
    return {"results": [{"plz": d["_id"], "name": d["name"], "canton": d["canton"]} for d in docs]}


@app.route("/api/geocode")
def search_address():
    query = request.args.get("q", "").strip()
    if len(query) < 3:
        return error("Adresse muss mindestens 3 Zeichen enthalten", 400)
    try:
        return {"results": geocode_address(query)}
    except (URLError, TimeoutError, ValueError) as e:
        app.logger.error("Adresssuche via geo.admin.ch fehlgeschlagen: %s", e)
        return error("Adresssuche momentan nicht verfügbar", 502)


@app.route("/api/score", methods=["POST"])
def post_score():
    """Score für PLZ oder Adresse + Radius + Antworten."""
    code = (request.form.get("plz") or "").strip()
    app.logger.info("score: location=%s radius=%s", code or request.form.get("location_label"),
                    request.form.get("radius"))
    if code and not PLZ_RE.match(code):
        return error("Bitte eine 4-stellige PLZ oder bekannte Adresse eingeben", 400)
    radius = parse_radius(request.form.get("radius", 1.5))
    if radius is None:
        return error("Ungültiger Radius", 400)

    levels = {}
    for k in SCORE_KEYS:
        try:
            levels[k] = min(max(int(request.form.get("w_" + k, 1)), 0), 2)
        except ValueError:
            levels[k] = 1

    doc = None
    if code:
        doc = plz.find_one({"_id": code})
        if doc is None:
            return error(f"PLZ {code} nicht gefunden", 404)
        location = location_doc(doc)
        lat, lon = doc["lat"], doc["lon"]
    else:
        try:
            lat = float(request.form["center_lat"])
            lon = float(request.form["center_lon"])
        except (KeyError, TypeError, ValueError):
            return error("Bitte eine PLZ oder bekannte Adresse eingeben", 400)
        if not valid_coords(lat, lon):
            return error("Ungültige Adresse", 400)
        label = (request.form.get("location_label") or "").strip()
        if not label:
            return error("Bitte eine bekannte Adresse auswählen", 400)
        location = {
            "plz": None,
            "name": label,
            "label": label,
            "gemeinde": None,
            "canton": None,
            "lat": lat,
            "lon": lon,
            "center_source": "address",
        }

    ref = reference_data()
    if ref is None or (doc is not None and doc.get("hochschule") is None):
        return error("Referenzwerte fehlen -> app/import_plz.py ausführen", 503)
    nearest_uni = (doc["hochschule"] if doc is not None
                   else hochschulen.nearest(lat, lon, ref["hochschul_sites"]))
    if nearest_uni is None:
        return error("Keine Hochschul-Standorte gefunden -> app/import_plz.py ausführen", 503)
    i = scoring.radius_index(radius)
    refs = ref["refs"][i]
    hs_ref = ref["hochschule_ref_km"]
    counts = count_by_category(lat, lon, radius)
    result = scoring.compute(counts, radius, refs, levels, nearest_uni["dist"] / 1000, hs_ref)

    # Vergleich: gleiche Gewichte + gleicher Radius auf alle CH-PLZ anwenden -> Perzentil
    weights = scoring.weights_from_levels(levels)
    distribution = []
    for c, hs_km in ref["plz_data"]:
        subs = scoring.subscores(c[i], refs, hs_km, hs_ref)
        distribution.append(round(scoring.total_score(subs, weights)))

    result.update(
        location=location,
        radius=radius,
        area_km2=round(scoring.area_km2(radius), 2),
        total_pois=sum(counts.values()),
        percentile=scoring.percentile(result["score"], distribution),
        ref_percentile=ref["percentile"],
        n_plz=len(distribution),
        hochschule_ref_percentile=scoring.REF_DIST_PERCENTILE,
        nearest_hochschule=nearest_uni,
    )
    return result


@app.route("/api/pois")
def get_pois():
    """Alle POIs im Umkreis, optional gefiltert: ?lat=..&lon=..&radius=..&categories=lernen,essen"""
    try:
        lat = float(request.args["lat"])
        lon = float(request.args["lon"])
    except (KeyError, ValueError):
        return error("lat und lon sind Pflicht", 400)
    if not valid_coords(lat, lon):
        return error("Ungültige Koordinaten", 400)
    radius = parse_radius(request.args.get("radius", 1.5))
    if radius is None:
        return error("Ungültiger Radius", 400)

    query = geo_filter(lat, lon, radius)
    cats = request.args.get("categories")
    if cats:
        query["category"] = {"$in": [c for c in cats.split(",") if c in CATEGORY_KEYS]}

    res = []
    for d in amenities.find(query):
        p_lon, p_lat = d["location"]["coordinates"]
        res.append({
            "id": d["_id"],
            "name": d.get("name"),
            "amenity": d["amenity"],
            "category": d["category"],
            "lat": p_lat,
            "lon": p_lon,
            "dist": round(scoring.haversine_m(lat, lon, p_lat, p_lon)),
            "street": " ".join(x for x in [d.get("street"), d.get("housenumber")] if x) or None,
            "opening_hours": d.get("opening_hours"),
            "website": d.get("website"),
        })
    res.sort(key=lambda p: p["dist"])
    return {"count": len(res), "pois": res}


if __name__ == "__main__":
    # Port per Umgebungsvariable änderbar, z.B. PORT=5001 (macOS: AirPlay belegt teils 5000)
    app.run(port=int(os.environ.get("PORT", 5000)), debug=True)

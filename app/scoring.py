"""Score-Logik. Reine Funktionen ohne DB-Zugriff, damit sie einzeln testbar sind.

Ablauf (Details: docs/score.qmd):
  1. n_k      = Anzahl POIs der Kategorie k im Umkreis r
  2. ref_k(r) = 99. Perzentil von n_k über alle CH-PLZ beim gleichen Radius r (Import)
  3. s_k      = 100 * min(1, ln(1 + n_k) / ln(1 + ref_k))    Teilscore 0..100 (6 POI-Kategorien)
     s_H      = 100 * (1 - min(1, ln(1 + d) / ln(1 + d_ref)))  Teilscore "Nähe Hochschule"
                d = Luftlinie zur nächsten Hochschule [km], d_ref = P90 von d über alle CH-PLZ (Import)
  4. w_k      = LEVEL_WEIGHTS[Antwort]                       0.5 / 1 / 2 (für alle 7 Attribute)
  5. Score    = sum(w_k * s_k) / sum(w_k)                    0..100
"""

import math

from categories import CATEGORIES, CATEGORY_KEYS, HOCHSCHULE, LEVEL_LABELS, LEVEL_WEIGHTS, SCORE_ATTRIBUTES

EARTH_RADIUS_KM = 6378.1  # Erdradius wie in der MongoDB-Doku für $centerSphere
RADII = [0.5 * i for i in range(1, 11)]  # erlaubte Radien (Slider): 0.5 .. 5 km
REF_PERCENTILE = 99
REF_DIST_PERCENTILE = 90  # d_ref: ab dieser Distanz zur Hochschule gibt es 0 Punkte


def snap_radius(radius_km):
    """Radius auf die 0.5-km-Stufen runden (nur für diese gibt es Referenzwerte)."""
    return min(RADII, key=lambda r: abs(r - radius_km))


def radius_index(radius_km):
    return RADII.index(snap_radius(radius_km))


def area_km2(radius_km):
    return math.pi * radius_km ** 2


def density(count, radius_km):
    return count / area_km2(radius_km)


def subscore(count, ref):
    """Log-Normierung gegen Referenzanzahl ref (P99 CH, gleicher Radius). Abnehmender Grenznutzen."""
    if ref <= 0:
        return 0.0
    return 100 * min(1.0, math.log1p(count) / math.log1p(ref))


def distance_subscore(dist_km, ref_km):
    """Teilscore Nähe Hochschule: 100 bei 0 km, 0 ab ref_km. Log -> die ersten km zählen am meisten."""
    if ref_km <= 0:
        return 0.0
    return 100 * (1 - min(1.0, math.log1p(dist_km) / math.log1p(ref_km)))


def subscores(counts, refs, hochschule_km, hochschule_ref_km):
    """Alle 7 Teilscores. counts/refs: dict Kategorie -> Wert beim gewählten Radius."""
    subs = {k: subscore(counts.get(k, 0), refs[k]) for k in CATEGORY_KEYS}
    subs[HOCHSCHULE["key"]] = distance_subscore(hochschule_km, hochschule_ref_km)
    return subs


def percentile_value(values, q):
    """q-Perzentil (0..100) mit linearer Interpolation, wie numpy.percentile."""
    values = sorted(values)
    pos = (len(values) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def total_score(subscores, weights):
    """Gewichteter Mittelwert. subscores/weights: dict key -> Wert."""
    w_sum = sum(weights.values())
    return sum(weights[k] * subscores[k] for k in weights) / w_sum


def weights_from_levels(levels):
    """levels: dict key -> 0/1/2 (Antworten). Fehlende Antworten = mittel."""
    return {a["key"]: LEVEL_WEIGHTS[levels.get(a["key"], 1)] for a in SCORE_ATTRIBUTES}


def compute(counts, radius_km, refs, levels, hochschule_km, hochschule_ref_km):
    """Berechnet Score + Aufschlüsselung pro Attribut (für Radar-Chart und Tabelle).

    Zeilen: 6 POI-Kategorien (kind "anzahl") + Nähe Hochschule (kind "distanz").
    """
    weights = weights_from_levels(levels)
    w_sum = sum(weights.values())
    subs = subscores(counts, refs, hochschule_km, hochschule_ref_km)
    rows = []
    for a in SCORE_ATTRIBUTES:
        k = a["key"]
        row = {
            "key": k,
            "label": a["label"],
            "color": a["color"],
            "subscore": round(subs[k], 1),
            "level": levels.get(k, 1),
            "level_label": LEVEL_LABELS[levels.get(k, 1)],
            "weight": weights[k],
            "contribution": round(weights[k] * subs[k] / w_sum, 1),  # Punkte am Gesamtscore
        }
        if k == HOCHSCHULE["key"]:
            row.update(kind="distanz", dist_km=round(hochschule_km, 2), ref=round(hochschule_ref_km, 2))
        else:
            n = counts.get(k, 0)
            row.update(kind="anzahl", count=n, density=round(density(n, radius_km), 2), ref=round(refs[k], 2))
        rows.append(row)
    return {"score": round(total_score(subs, weights)), "categories": rows}


def percentile(score, distribution):
    """Anteil (in %) der Werte in distribution, die kleiner als score sind."""
    if not distribution:
        return None
    below = sum(1 for x in distribution if x < score)
    return math.floor(100 * below / len(distribution))  # abrunden: nie "100 %", wenn andere gleich gut sind


def haversine_m(lat1, lon1, lat2, lon2):
    """Distanz in Metern zwischen zwei WGS84-Punkten."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * 1000 * math.asin(math.sqrt(a))


if __name__ == "__main__":
    # Kleiner Selbsttest: python app/scoring.py
    refs = {c["key"]: 50.0 for c in CATEGORIES}
    assert snap_radius(1.3) == 1.5 and radius_index(5) == 9
    assert percentile_value([1, 2, 3, 4, 5], 50) == 3
    assert subscore(0, 50) == 0
    assert subscore(50, 50) == 100
    assert subscore(500, 50) == 100
    assert distance_subscore(0, 30) == 100
    assert distance_subscore(30, 30) == 0 and distance_subscore(80, 30) == 0
    assert distance_subscore(1, 30) > distance_subscore(5, 30) > distance_subscore(20, 30)
    r_all_mid = compute({k: 100 for k in refs}, 1.5, refs, {}, 0, 30)
    assert r_all_mid["score"] == 100 and len(r_all_mid["categories"]) == 7
    r_party = compute({"nachtleben": 300}, 1.5, refs, {"nachtleben": 2}, 30, 30)
    r_noparty = compute({"nachtleben": 300}, 1.5, refs, {"nachtleben": 0}, 30, 30)
    assert r_party["score"] > r_noparty["score"]
    r_uni = compute({}, 1.5, refs, {"hochschule": 2}, 0.5, 30)
    r_nouni = compute({}, 1.5, refs, {"hochschule": 0}, 0.5, 30)
    assert r_uni["score"] > r_nouni["score"]
    assert abs(sum(c["contribution"] for c in r_uni["categories"]) - r_uni["score"]) < 1
    assert percentile(50, [10, 20, 60, 70]) == 50
    assert 19000 < haversine_m(47.3779, 8.5403, 47.5000, 8.7237) < 20500  # ZH HB - Winterthur HB
    print("ok", r_all_mid["score"], r_party["score"], r_noparty["score"])

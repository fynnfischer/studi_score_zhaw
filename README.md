# StudiScore

**Wie studierendenfreundlich ist deine Region?** PLZ, Ort oder Adresse eingeben, Umkreis und Prioritäten wählen →
Score 0–100, Karte mit allen Orten im Umkreis, Diagramme zur Zusammensetzung und Rang gegenüber allen Schweizer PLZ.

DS.PM3 · ZHAW · HS26 · Team 3: Lewis Birrer, Fynn Fischer, Fiton Sallahaj

📄 Technische Doku: <https://fynnfischer.github.io/studi_score_zhaw/> ·
Projektdokumentation (LNW2): [`bericht/T3_LNW2_Birrer_Fischer_Sallahaj.pdf`](bericht/T3_LNW2_Birrer_Fischer_Sallahaj.pdf)

![StudiScore: Resultat für 8400 Winterthur](bericht/img/resultat-winterthur.png)

## Schnellstart

Voraussetzungen: **Python ≥ 3.12**, **MongoDB** auf `localhost:27017`, Internet (Kartenkacheln, CDN, PLZ-Download).

```bash
git clone https://github.com/fynnfischer/studi_score_zhaw.git && cd studi_score_zhaw

# 1. Abhängigkeiten (Flask, pymongo)
uv sync

# 2. Kurs-Datensatz osm-output-json.zip (Moodle SW 1) unverändert nach data/ kopieren – nicht im Repo

# 3. Daten in MongoDB importieren (einmalig, < 1 min)
uv run python app/import_osm.py      # OSM-Amenities -> osm.amenities
uv run python app/import_plz.py      # PLZ + Referenzwerte -> osm.plz, osm.meta (lädt swisstopo-CSV)

# 4. Server starten
uv run python app/server.py          # -> http://127.0.0.1:5000/
```

**Ohne uv:** `python -m venv .venv`, aktivieren (`source .venv/bin/activate` bzw. `.venv\Scripts\activate`),
`pip install -r requirements.txt`, danach überall `python` statt `uv run python`.

**MongoDB installieren:** macOS `brew tap mongodb/brew && brew install mongodb-community && brew services start mongodb-community` ·
Windows: Installer von mongodb.com mit „Install as Service“. Andere Adresse: `MONGO_HOST` / `MONGO_PORT`.

## Vorgaben DS.PM3 → wo im Code

| Vorgabe | Umsetzung |
|---|---|
| MongoDB | `app/db.py`, Importer `app/import_osm.py`, `app/import_plz.py` (2dsphere-Index für Umkreissuche) |
| Flask | `app/server.py` (JSON-API unter `/api/…`, liefert das Frontend aus) |
| Web-Browser | `app/static/index.html`, `app/static/css/style.css` |
| jQuery | `app/static/js/app.js` (Ajax, DOM, Events) |
| Leaflet | Karte mit allen POIs im Umkreis, Filter pro Kategorie, nächste Hochschule (`app.js`, `initMap`, `loadPois`) |
| Chart.js | Netzdiagramm (Score-Zusammensetzung) und Balkendiagramm (Orte pro Kategorie), `app.js` |

**Funktionen:** Suche nach PLZ, Ort oder Adresse (geo.admin.ch) · Umkreis 0.5–5 km · 7 Prioritäten (6 Amenity-Kategorien
\+ Nähe zur nächsten Hochschule) · Score 0–100 mit Aufschlüsselung · Rang gegenüber allen 3'190 Schweizer PLZ ·
KPIs und Liste der nächsten Orte · Live-Neuberechnung bei Änderungen. Score-Formel: [Doku → Score](https://fynnfischer.github.io/studi_score_zhaw/score.html).

## Projektstruktur

```
app/
  server.py        Flask-App und API-Routen
  scoring.py       Score-Berechnung (reine Funktionen)
  categories.py    Kategorien, OSM-amenity-Werte, Gewichte
  hochschulen.py   Erkennung der nächsten Hochschule aus OSM-Daten
  import_osm.py    Import Kurs-Datensatz -> MongoDB
  import_plz.py    Import PLZ-Zentren + Referenzwerte -> MongoDB
  db.py            MongoDB-Verbindung
  static/          Frontend (index.html, css/, js/app.js)
tests/             Unit-Tests (MongoDB gemockt)
docs/              Technische Doku (Quarto-Website, inkl. EDA-Notebook)
bericht/           Projektdokumentation LNW2 (Typst-Quelle + PDF)
data/              Rohdaten, nicht im Git (siehe data/README.md)
```

## Tests

```bash
uv run python -m unittest discover -s tests                       # ohne laufende MongoDB
uv run --with coverage coverage run -m unittest discover -s tests && uv run --with coverage coverage report -m
```

## Probleme?

| Symptom | Lösung |
|---|---|
| `Kurs-Datensatz fehlt` | `osm-output-json.zip` nach `data/` kopieren |
| `503 Datenbank nicht erreichbar` | MongoDB starten |
| `503 Referenzwerte fehlen` | `app/import_plz.py` ausführen, Server neu starten |
| `403` auf `localhost:5000` (macOS, AirPlay) | `http://127.0.0.1:5000/` öffnen oder `PORT=5001 uv run python app/server.py` |

Ausführlich: [Doku → Setup](https://fynnfischer.github.io/studi_score_zhaw/setup.html).

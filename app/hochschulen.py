"""Nächste Hochschule: OSM-Eintrag -> Hochschule (deutscher Name). Reine Funktionen ohne DB-Zugriff.

Warum nötig (siehe EDA):
- Viele Einträge sind Institute/Gebäude ("Geographisches Institut", "Settore B"), nicht die Hochschule selbst.
- Fachhochschulen (ZHAW, HSLU, BFH, ...) sind in OSM meist "college", zusammen mit Berufsschulen usw.
- EPFL, UNIL, FHNW haben im Kurs-Datensatz keinen university/college-Node, aber ihre Campus-Bibliotheken.

Vorgehen: Kandidaten = university, college, library. Die Hochschule wird bestimmt über
  1. Domain der Website (zuverlässigste Quelle, z. B. *.unibe.ch -> Universität Bern)
  2. Muster in Name + Betreiber (operator)
Einträge ohne erkennbare Hochschule (Berufsschulen, Gemeindebibliotheken, ...) werden ignoriert.
"""

import re

CANDIDATE_AMENITIES = ["university", "college", "library"]

# Website-Domain -> Hochschule (gilt auch für Subdomains, z. B. hkb.bfh.ch)
DOMAINS = {
    "ethz.ch": "ETH Zürich",
    "epfl.ch": "ETH Lausanne (EPFL)",
    "uzh.ch": "Universität Zürich",
    "unibe.ch": "Universität Bern",
    "unibas.ch": "Universität Basel",
    "unige.ch": "Universität Genf",
    "unil.ch": "Universität Lausanne",
    "unifr.ch": "Universität Freiburg",
    "unilu.ch": "Universität Luzern",
    "unisg.ch": "Universität St. Gallen",
    "unine.ch": "Universität Neuenburg",
    "usi.ch": "Universität der italienischen Schweiz (USI)",
    "zhaw.ch": "ZHAW",
    "hslu.ch": "Hochschule Luzern (HSLU)",
    "bfh.ch": "Berner Fachhochschule (BFH)",
    "fhnw.ch": "Fachhochschule Nordwestschweiz (FHNW)",
    "ost.ch": "Ostschweizer Fachhochschule (OST)",
    "fhgr.ch": "Fachhochschule Graubünden",
    "zhdk.ch": "Zürcher Hochschule der Künste (ZHdK)",
    "supsi.ch": "Fachhochschule der italienischen Schweiz (SUPSI)",
    "hes-so.ch": "Fachhochschule Westschweiz (HES-SO)",
    "hesge.ch": "Fachhochschule Westschweiz (HES-SO)",
    "hevs.ch": "Fachhochschule Westschweiz (HES-SO)",
    "heig-vd.ch": "Fachhochschule Westschweiz (HES-SO)",
    "manufacture.ch": "Fachhochschule Westschweiz (HES-SO)",
    "phzh.ch": "Pädagogische Hochschule Zürich",
    "phbern.ch": "Pädagogische Hochschule Bern",
    "phlu.ch": "Pädagogische Hochschule Luzern",
    "phsg.ch": "Pädagogische Hochschule St. Gallen",
    "fh-hwz.ch": "Hochschule für Wirtschaft Zürich (HWZ)",
    "hfh.ch": "Interkantonale Hochschule für Heilpädagogik (HfH)",
    "hefp.swiss": "Eidgenössische Hochschule für Berufsbildung (EHB)",
    "ehb.swiss": "Eidgenössische Hochschule für Berufsbildung (EHB)",
}

# Muster in "Name | Betreiber" -> Hochschule. Reihenfolge zählt (erster Treffer gewinnt).
PATTERNS = [
    (r"volkshochschule|croupier|^BNF\b", None),  # keine Hochschule bzw. kein Studienort (BNF = Programm Uni Bern)
    (r"\bEPFL\b|polytechnique f[ée]d[ée]rale", "ETH Lausanne (EPFL)"),
    (r"(?-i:\bETH\b)|eidgen[öo]ssische technische hochschule", "ETH Zürich"),
    (r"\bUZH\b|universit[äa]t z[üu]rich|university of zurich", "Universität Zürich"),
    (r"universit(ät|y of) bern|\buni bern\b", "Universität Bern"),
    (r"universit(ät|y of) basel", "Universität Basel"),
    (r"\bUNIGE\b|universit[ée] de gen[èe]ve", "Universität Genf"),
    (r"\bUNIL\b|universit[ée] de lausanne|unith[èe]que|internef", "Universität Lausanne"),
    (r"universit[ée] de fribourg|universit[äa]t freiburg", "Universität Freiburg"),
    (r"universit[äa]t luzern", "Universität Luzern"),
    (r"universit[äa]t st\.? ?gallen", "Universität St. Gallen"),
    (r"(?-i:\bUSI\b)|universit[àa] della svizzera italiana", "Universität der italienischen Schweiz (USI)"),
    (r"\bSUPSI\b|scuola universitaria professionale", "Fachhochschule der italienischen Schweiz (SUPSI)"),
    (r"haute [ée]cole f[ée]d[ée]rale en formation|\bHEFP\b|\bEHB\b", "Eidgenössische Hochschule für Berufsbildung (EHB)"),
    (r"\bZHAW\b", "ZHAW"),
    (r"\bZHdK\b|z[üu]rcher hochschule der k[üu]nste", "Zürcher Hochschule der Künste (ZHdK)"),
    (r"\bHSLU\b|hochschule luzern|lucerne school", "Hochschule Luzern (HSLU)"),
    (r"\bBFH\b|berner fachhochschule|hochschule der k[üu]nste bern|\bHKB\b", "Berner Fachhochschule (BFH)"),
    (r"\bFHNW\b|fachhochschule nordwestschweiz|schola cantorum basiliensis", "Fachhochschule Nordwestschweiz (FHNW)"),
    (r"geneva graduate institute", "Graduate Institute Genf (IHEID)"),
    (r"(?-i:\bOST\b)|ostschweizer fachhochschule", "Ostschweizer Fachhochschule (OST)"),
    (r"\bFHGR\b|fachhochschule graub[üu]nden", "Fachhochschule Graubünden"),
    (r"\bPH ?Z[üu]rich\b|p[äa]dagogische hochschule z[üu]rich", "Pädagogische Hochschule Zürich"),
    (r"\bPH ?Bern\b|p[äa]dagogische hochschule bern", "Pädagogische Hochschule Bern"),
    (r"p[äa]dagogische hochschule luzern", "Pädagogische Hochschule Luzern"),
    (r"p[äa]dagogische hochschule st\.? ?gallen", "Pädagogische Hochschule St. Gallen"),
    (r"hochschule f[üu]r wirtschaft z[üu]rich", "Hochschule für Wirtschaft Zürich (HWZ)"),
    (r"interkantonale hochschule f[üu]r heilp[äa]dagogik", "Interkantonale Hochschule für Heilpädagogik (HfH)"),
    (r"\bHES-?SO\b|haute [ée]cole sp[ée]cialis[ée]e|(?-i:\bHEAD\b|\bHETS\b)", "Fachhochschule Westschweiz (HES-SO)"),
    (r"haute [ée]cole (d[e']|du )", "Fachhochschule Westschweiz (HES-SO)"),  # HEG, HEAD, HEM, HETS, hepia, ...
]
_PATTERNS = [(re.compile(p, re.IGNORECASE), name) for p, name in PATTERNS]


def host(url):
    """'https://www.iee.unibe.ch/x' -> 'www.iee.unibe.ch' (auch ohne http://)."""
    m = re.match(r"^(?:[a-z]+://)?([^/:?#]+)", (url or "").strip().lower())
    return m.group(1) if m else ""


def institution(doc):
    """Deutscher Name der Hochschule für ein amenities-Dokument, None wenn keine erkennbar."""
    for url in (doc.get("website"), doc.get("contact:website")):
        h = host(url)
        for domain, name in DOMAINS.items():
            if h == domain or h.endswith("." + domain):
                return name
    text = " | ".join(x for x in (doc.get("name"), doc.get("operator")) if x)
    for pattern, name in _PATTERNS:
        if pattern.search(text):
            return name
    return None


if __name__ == "__main__":
    # Selbsttest: python app/hochschulen.py
    assert institution({"name": "Geographisches Institut", "website": "https://www.geography.unibe.ch/"}) == "Universität Bern"
    assert institution({"name": "Settore B", "operator": "SUPSI"}) == "Fachhochschule der italienischen Schweiz (SUPSI)"
    assert institution({"name": "Bibliothèque de l'EPFL", "website": "https://library.epfl.ch"}) == "ETH Lausanne (EPFL)"
    assert institution({"name": "ZHAW School of Engineering"}) == "ZHAW"
    assert institution({"name": "IDSIA USI-SUPSI"}) == "Universität der italienischen Schweiz (USI)"
    assert institution({"name": "europa", "website": "europa.unibas.ch"}) == "Universität Basel"
    assert institution({"name": "Volkshochschule"}) is None
    assert institution({"name": "Gemeindebibliothek Uster"}) is None
    assert institution({"name": "Haute école de croupier"}) is None
    print("ok")

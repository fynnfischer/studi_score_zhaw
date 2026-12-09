// LNW2 Projektdokumentation DS.PM3 – Team 3
// Layout nach "DS.PM3 Vorlage Projektdokumentation.docx" (A4, Arial 11 pt, Ränder 2.5/2.5/2.0 cm,
// Kopfzeile Modulname, Seitenzahl rechts in der Fusszeile).
// PDF erzeugen:  typst compile bericht/projektdokumentation.typ bericht/T3_LNW2_Birrer_Fischer_Sallahaj.pdf

#let team = "Team 3: Lewis Birrer, Fynn Fischer, Fiton Sallahaj"
#let app-titel = "StudiScore"
#let app-untertitel = "Wie studierendenfreundlich ist deine Region?"
#let abgabe = "12. Dezember 2026"   // Abgabedatum, bewusst fix (nicht automatisch)

#set document(title: "Projektdokumentation " + app-titel, author: ("Lewis Birrer", "Fynn Fischer", "Fiton Sallahaj"))
#set page(
  paper: "a4",
  margin: (top: 2.5cm, bottom: 2cm, x: 2.5cm),
  header: text(size: 9pt, fill: luma(90))[DS.PM3 - Frontend-, Web- und Software Engineering],
  footer: align(right, text(size: 9pt, context counter(page).display())),
)
#set text(font: "Arial", size: 11pt, lang: "de", region: "ch")
#set par(justify: true, leading: 0.6em, spacing: 0.73em)   // Vorlage: 8 pt nach Absatz
#show heading.where(level: 1): it => block(above: 0.95em, below: 0.5em, text(size: 13pt, weight: "bold", it))
#show heading.where(level: 2): it => block(above: 0.65em, below: 0.4em, text(size: 11pt, weight: "bold", it.body))
#set heading(numbering: (..n) => if n.pos().len() == 1 { numbering("1.", ..n) })
#set list(indent: 0.4em, spacing: 0.5em)

// Abbildungen: Bildunterschrift kursiv "Abbildung n: …" wie in der LNW2-Folie "Bild-Text-Kommunikation"
#set figure(supplement: "Abbildung", gap: 0.6em, placement: auto)  // fliessend: kein Loch vor Seitenende
#set figure.caption(separator: ": ")
#show figure.caption: set text(size: 9.5pt, style: "italic")
#show figure: set block(above: 0.8em, below: 0.8em)

// ---------- Titelseite ----------

#page(header: none, footer: none)[
  #text(size: 12pt, team)
  #v(0.3em)
  #text(size: 14pt, weight: "bold")[Projektdokumentation: #app-titel]

  #v(1fr)
  #align(center)[
    #text(size: 28pt, weight: "bold", app-titel) \
    #v(0.2em)
    #text(size: 15pt, app-untertitel)
  ]
  #v(1fr)

  #grid(
    columns: (auto, 1fr),
    column-gutter: 1em,
    row-gutter: 0.5em,
    [Modul:], [DS.PM3, ZHAW School of Engineering, HS 2026],
    [Dozierende:], [Roth (Technik), Spahni (Kommunikation)],
    [Abgabe:], [#abgabe],
  )
]

// ---------- Inhaltsverzeichnis ----------

#counter(page).update(1)
#outline(title: [Inhaltsverzeichnis], depth: 1, indent: 0em)
#v(0.5em)

// ---------- 1. Aufgabe ----------

= Aufgabe

== Projektauftrag
Im Modul DS.PM3 entwickeln Teams eine webbasierte Client-Server-Anwendung mit Python, die
OpenStreetMap-Daten (OSM) zu Amenities wie Restaurants, Bibliotheken oder Apotheken auswertet.
Grundlage ist ein Export aller Amenity-Punkte der Schweiz.

== Anforderungen
Vorgegeben sind MongoDB (Datenbank), Flask (Webserver), der Web-Browser als Client sowie jQuery,
Leaflet (Karte) und Chart.js (Diagramme). Als Minimum liest der Server OSM-Daten aus der Datenbank und
liefert sie an den Client, der die Orte auf einer Karte und eine Statistik in einem Diagramm zeigt;
weitere Funktionen verbessern die Bewertung. Daraus leiteten wir eigene Anforderungen ab: Die Suche
versteht Postleitzahlen, Orte und Adressen, Umkreis und Prioritäten sind wählbar, und das Resultat
erscheint als Kennzahl, auf einer Karte und in Diagrammen.

== Ziele
StudiScore soll für jeden Ort in der Schweiz mit einem Wert von 0 bis 100 zeigen, wie
studierendenfreundlich die Umgebung gemessen an den persönlichen Prioritäten ist. Konkret soll die
Anwendung die ganze Schweiz abdecken, den Score auch für Laien nachvollziehbar aufschlüsseln und das
Resultat ohne spürbare Wartezeit liefern.

// ---------- 2. Kontext ----------

= Kontext

== Hintergrund und Motivation
Wer ein Studium beginnt, muss oft aus der Ferne entscheiden, wo man wohnen möchte. Mietinserate zeigen
die Wohnung, aber kaum die Umgebung: Wie weit ist die nächste Hochschule? Gibt es Cafés, Bars, Kultur,
Velo-Verleih oder eine Apotheke in der Nähe? Diese Informationen stecken in OSM, sind für Laien aber
nicht zugänglich. StudiScore fasst sie zu einer vergleichbaren Kennzahl zusammen.

== Zielgruppe
StudiScore richtet sich an Studieninteressierte und Studierende, die einen Wohn- oder Studienort
suchen oder Orte vergleichen. Fachwissen braucht es nicht: Eingegeben werden nur eine Postleitzahl,
ein Ort oder eine Adresse und die eigenen Prioritäten.

// ---------- 3. Umsetzung ----------

= Umsetzung

== Vorgehen im Projekt
Wir arbeiteten mit einer vereinfachten Form von Scrum und regelmässigen Jour Fixes. Auf eine
explorative Analyse der OSM-Daten (Jupyter-Notebook) folgten Datenimport, Server-Schnittstelle (API)
und Frontend. Der Code liegt in
einem gemeinsamen GitHub-Repository; neue Funktionen entstanden in eigenen Branches und wurden über
Pull Requests zusammengeführt.

#figure(
  {
    let knoten(titel, inhalt) = rect(
      width: 100%, radius: 3pt, inset: 4pt, stroke: 0.6pt + luma(110), fill: luma(246),
    )[#text(size: 9pt, weight: "bold", titel) \ #text(size: 8pt, inhalt)]
    let pfeil(label, zeichen: "⇄") = align(center, stack(
      spacing: 2pt, text(size: 7.5pt, fill: luma(70), label), text(size: 11pt, zeichen),
    ))
    // senkrechte Pfeile: Zeichen und Beschriftung nebeneinander (spart Höhe)
    let hpfeil(zeichen, label) = align(center, text(size: 7.5pt, fill: luma(70))[#text(size: 10pt, fill: black, zeichen) #label])
    set par(justify: false)
    grid(
      columns: (1fr, 1.4cm, 1fr, 1.4cm, 1fr),
      row-gutter: 3pt,
      align: horizon,
      knoten[Browser (Client)][index.html, app.js \ jQuery, Leaflet, Chart.js],
      pfeil[Ajax, JSON],
      knoten[Flask-Server][server.py: API-Routen \ scoring.py: Score-Berechnung],
      pfeil[pymongo],
      knoten[MongoDB][Datenbank osm: amenities \ (Geo-Index), plz, meta],
      [], [], hpfeil[⇅][Adresssuche], [], hpfeil[↑][einmaliger Import],
      [], [],
      knoten[geo.admin.ch][Adresse → Koordinaten],
      [],
      knoten[Importer][import_osm.py (OSM) \ import_plz.py (PLZ)],
    )
  },
  caption: [Client-Server-Architektur von StudiScore],
) <architektur>

@architektur zeigt den Aufbau: Der Browser holt alle Daten per Ajax als JSON vom Flask-Server. Dieser
liest die Orte mit Geo-Abfragen aus MongoDB und berechnet den Score. Zwei Import-Skripte befüllen die
Datenbank einmalig; für die Adresssuche nutzt der Server den Geodienst des Bundes (geo.admin.ch).

*Einsatz der OSM-Daten:* Aus den 314’567 Punkten des Kursdatensatzes übernimmt der Import 41’426
Orte mit 27 Amenity-Werten, die wir sechs Kategorien zuordnen (Lernen, Essen & Kaffee, Nachtleben,
Kultur & Freizeit, Mobilität, Alltag & Gesundheit). Als Geo-Punkte gespeichert, findet MongoDB alle
Orte in einem Umkreis direkt; Name, Adresse, Öffnungszeiten und Website erscheinen in den Kartenpopups. Als siebtes Kriterium bestimmt die
Anwendung die nächste Hochschule anhand der OSM-Angaben zu Name, Betreiber und Website.

== Besondere Herausforderungen
Die erste Idee, Orte über ihre Postleitzahl zu zählen, scheiterte an der Datenqualität: Bei rund
60 % der Punkte fehlt die Postleitzahl. Wir zählen deshalb alle Orte in einem wählbaren Umkreis
(0.5 bis 5 km) um ein Zentrum. Die zweite Herausforderung war die Vergleichbarkeit: Orte zum Essen gibt es rund fünfzehnmal mehr als Lernorte wie Bibliotheken, und eine Grossstadt würde alle anderen Orte auf
null drücken. Drittens sind Hochschulen in OSM uneinheitlich erfasst (Institute, Gebäude,
Bibliotheken); wir erkennen sie über Website-Domain und typische Namensmuster.

== Wichtige technische Entscheidungen
- *Normierung pro Kategorie und Radius:* Jede Anzahl wird mit dem Wert der bestversorgten 1 % aller
  3’190 Postleitzahlen verglichen (99. Perzentil), der 100 Punkte ergibt. So verzerren Ausreisser wie
  die Zürcher Innenstadt die Skala nicht.
- *Logarithmische Skala:* Die erste Bibliothek in der Nähe zählt mehr als die zwanzigste.
- *Gewichteter Mittelwert:* Die Antworten „nicht wichtig“, „mittel“ und „wichtig“ ergeben die
  Gewichte 0.5, 1 und 2; der Score ist $S = (sum_k w_k s_k) \/ (sum_k w_k)$. Das Mindestgewicht
  0.5 verhindert, dass eine Kategorie ganz wegfällt.
- *Vorberechnung beim Import:* Referenzwerte und nächste Hochschule je Postleitzahl stehen bereit;
  eine Anfrage dauert rund 30 Millisekunden.

#figure(
  box(stroke: 0.5pt + black, image("img/resultat-winterthur.png", width: 13.5cm)),
  caption: [Resultat für 8400 Winterthur mit Score, Karte und Score-Zusammensetzung],
) <resultat>

@resultat zeigt das Ergebnis für Winterthur (Umkreis 1.5 km, mittlere Prioritäten): 93 Punkte, besser
als 98 % aller Postleitzahlen. Die Karte zeigt die 422 gefundenen Orte nach Kategorie und die ZHAW als
nächste Hochschule, das Netzdiagramm die Teilscores der sieben Kriterien; in der App folgen ein
Balkendiagramm der Orte pro Kategorie und die Aufschlüsselung des Scores.

*Evaluation:* Automatisierte Tests prüfen Score-Berechnung, Hochschulerkennung, Datenimport und
Schnittstelle. An bekannten Orten ist der Score plausibel: Zürich, Bern und Winterthur erreichen über
90 Punkte, abgelegene Orte wie Scuol rund 30. Damit sind die Ziele erreicht: Alle 3’190 Postleitzahlen
und jede Schweizer Adresse lassen sich bewerten, jeder Teilscore ist sichtbar, und ein Resultat liegt
in Sekundenbruchteilen vor.

// ---------- 4. Rückblick ----------

= Rückblick (Lessons Learned)

== Was lief gut?
Die frühe Datenanalyse hat sich gelohnt: Probleme wie die fehlenden Postleitzahlen erkannten wir,
bevor die Architektur feststand. Die Score-Berechnung haben wir von Anfang an ohne Datenbankzugriff
geschrieben, wodurch sie einfach zu testen und anzupassen war. Die Arbeit mit Branches und Pull
Requests erlaubte paralleles Arbeiten, ohne sich gegenseitig zu blockieren.

== Was lief weniger gut?
Die Erkennung der Hochschulen kostete deutlich mehr Zeit als geplant und bleibt eine Heuristik. Tests
schrieben wir erst spät; eine gründliche Prüfung kurz vor der Abgabe deckte noch Fehler auf, etwa
dass die Suche nach „Bern“ zuerst Bernex fand oder dass bei schnellem Klicken Score und Karte nicht
zusammenpassten. Zudem zeigte sich, dass KI-generierter Code stets kritisch geprüft werden muss.

// ---------- 5. Ausblick ----------

= Ausblick

== Mögliche Erweiterungen
Statt der Luftlinie könnte die Reisezeit mit dem öffentlichen Verkehr einfliessen. Weitere Kriterien
wie Mietpreise oder Sportanlagen würden das Bild vervollständigen. Für die Nutzenden wären ein
direkter Vergleich zweier Orte und ein Link zum Teilen eines Resultats hilfreich.

== Verbesserungspotenzial
Der Import berücksichtigt nur einzelne Punkte; Hochschul-Campus und grosse Gebäude sind in OSM oft als
Flächen erfasst und fehlen deshalb. Zudem misst der Score nur das Angebot, nicht dessen Qualität,
und hängt davon ab, wie vollständig eine Region in OSM erfasst ist.

// ---------- 6. KI-Deklaration ----------

= KI-Deklaration
Gemäss ZHAW-Merkblatt „Verwendung von generativer KI in Arbeiten“ deklarieren wir folgende KI-Systeme;
alle KI-generierten Inhalte hat das Team geprüft, getestet und überarbeitet.

#table(
  columns: (auto, 1fr),
  inset: 5pt,
  stroke: 0.5pt + luma(150),
  table.header([*KI-System*], [*Verwendungszweck*]),
  [Claude Opus 5.5 und \ Claude Sonnet (Anthropic)],
  [Code-Generierung, Fehlersuche und Tests, Abgleich mit den Modulanforderungen, Strukturierung
   und Entwurf der technischen Dokumentation und dieser Projektdokumentation],
)

#set text(size: 8.5pt)
#set par(justify: false)
*Quellen:* OpenStreetMap-Mitwirkende: Amenity-Export Schweiz (Kursdatensatz DS.PM3), ODbL ·
swisstopo: Amtliches Ortschaftenverzeichnis · geo.admin.ch: SearchServer-API ·
ZHAW: Merkblatt „Verwendung von generativer KI in Arbeiten“

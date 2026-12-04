// StudiScore Frontend: jQuery (Ajax + DOM), Leaflet (Karte), Chart.js (Radar)

// Deutsche Bezeichnungen für die OSM amenity-Werte (Popup + Liste)
const AMENITY_LABELS = {
  library: "Bibliothek", university: "Universität", college: "Hochschule/Schule",
  cafe: "Café", restaurant: "Restaurant", fast_food: "Fast Food", food_court: "Food Court", ice_cream: "Glace",
  bar: "Bar", pub: "Pub", nightclub: "Club", biergarten: "Biergarten",
  cinema: "Kino", theatre: "Theater", arts_centre: "Kulturzentrum", community_centre: "Gemeinschaftszentrum",
  events_venue: "Eventlokal",
  bicycle_rental: "Veloverleih", bus_station: "Busbahnhof", car_sharing: "Carsharing", ferry_terminal: "Schiffsstation",
  pharmacy: "Apotheke", doctors: "Arztpraxis", atm: "Bankomat", bank: "Bank", post_office: "Post", marketplace: "Markt"
};
const LEVELS = ["nicht wichtig", "mittel", "wichtig"];

let categories = [];      // aus /api/categories: 6 POI-Kategorien (Karte, Legende)
let attributes = [];      // alle 7 Score-Attribute = Kategorien + Nähe Hochschule (Fragen, Chips, Radar)
let catByKey = {};
let map, radarChart, countChart;
let centerMarker = null, radiusCircle = null, uniMarker = null, uniLine = null;
const UNI_COLOR = "#8a6a43";   // Farbe des Attributs "Nähe Hochschule" (categories.py)
let layers = {};          // Kategorie -> L.layerGroup
let hidden = {};          // Kategorie -> true, wenn auf der Karte ausgeblendet
let lastResult = null;
let lastPois = [];
let recalcTimer = null;
let selectedLocation = null;
let suggestTimer = null;
let suggestSequence = 0;
let suggestLocalRequest = null;
let suggestAddressRequest = null;
let scoreSequence = 0;    // nur die Antwort auf die letzte Berechnung anzeigen (schnelles Klicken)
let poiSequence = 0;

// ---------- Hilfsfunktionen ----------

function esc(text) {
  return $("<div>").text(text == null ? "" : text).html();
}

// OSM-Website-Tag -> sicherer Link: fehlendes Schema ergänzen, nur http(s) zulassen
function safeUrl(url) {
  url = $.trim(url || "");
  if (!url) return null;
  if (/^https?:\/\//i.test(url)) return url;
  if (/^[a-z][a-z0-9+.-]*:/i.test(url)) return null;   // javascript:, mailto: usw.
  return "https://" + url;
}

function websiteLink(url) {
  const href = safeUrl(url);
  return href ? '<br><a href="' + esc(href) + '" target="_blank" rel="noopener">Website</a>' : "";
}

function apiError(xhr, fallback) {
  return xhr.responseJSON && xhr.responseJSON.error ? xhr.responseJSON.error : fallback;
}

function formatDist(m) {
  return m < 1000 ? m + " m" : (m / 1000).toFixed(1) + " km";
}

function setStatus(text, loading) {
  $("#status, #landing-status").text(text || "").toggleClass("loading", !!loading);
}

// kleiner Fortschrittsring (SVG) für den Teilscore
function ring(percent, color) {
  const r = 15, c = 2 * Math.PI * r;
  const filled = (percent / 100) * c;
  return '<svg class="ring" viewBox="0 0 36 36">' +
    '<circle cx="18" cy="18" r="' + r + '" fill="none" stroke="#eceef2" stroke-width="4"/>' +
    '<circle cx="18" cy="18" r="' + r + '" fill="none" stroke="' + color + '" stroke-width="4" stroke-linecap="round"' +
    ' stroke-dasharray="' + filled + ' ' + c + '" transform="rotate(-90 18 18)"/></svg>';
}

function levelBars(level) {
  let html = '<span class="bars">';
  for (let i = 0; i < 3; i++) html += '<i class="' + (i <= level ? "on" : "") + '"></i>';
  return html + "</span>";
}

// ---------- Aufbau: Fragen, Legende, Karte, Chart ----------

function buildQuestions() {
  const box = $("#questions").empty();
  attributes.forEach(function (c) {
    let seg = '<div class="segmented">';
    LEVELS.forEach(function (label, i) {
      const id = "w_" + c.key + "_" + i;
      seg += '<input type="radio" form="score-form" name="w_' + c.key + '" id="' + id + '" value="' + i + '"' +
        (i === 1 ? " checked" : "") + '><label for="' + id + '">' + label + "</label>";
    });
    seg += "</div>";
    box.append(
      '<div class="question">' +
      '<span class="q-dot" style="background:' + c.color + '"></span>' +
      '<div class="q-text">' + esc(c.label) + "</div>" +
      seg + "</div>"
    );
  });
}

// Kompakte Prioritäten im Resultat: Klick wechselt nicht wichtig -> mittel -> wichtig
function buildPrioChips() {
  const box = $("#prio-chips").empty();
  box.append('<span class="muted small prio-label">Prioritäten</span>');
  attributes.forEach(function (c) {
    box.append('<span class="prio-chip" data-key="' + c.key + '"><i class="dot" style="background:' + c.color +
      '"></i>' + esc(c.label) + ' <span class="lvl"></span></span>');
  });
  updateCompact();
}

function currentLevel(key) {
  return Number($('input[name="w_' + key + '"]:checked').val());
}

// Kompakte Steuerung an die Hauptfelder (Schritt 2) angleichen
function updateCompact() {
  attributes.forEach(function (c) {
    const level = currentLevel(c.key);
    const chip = $('.prio-chip[data-key="' + c.key + '"]');
    chip.removeClass("level-0 level-1 level-2").addClass("level-" + level)
      .attr("title", c.label + ": " + LEVELS[level] + " (klicken zum Ändern)");
    chip.find(".lvl").html(levelBars(level));
  });
  const r = $("#radius").val();
  $("#radius-compact").val(r);
  $("#radius-compact-value, #radius-value").text(r + " km");
}

function scheduleRecalc() {
  if (!lastResult) return;
  clearTimeout(recalcTimer);
  recalcTimer = setTimeout(function () { calculate(false); }, 250);
}

function buildLegend() {
  const box = $("#legend").empty();
  categories.forEach(function (c) {
    const chip = $('<span class="chip" data-key="' + c.key + '"><i style="background:' + c.color + '"></i>' + esc(c.label) + "</span>");
    box.append(chip);
  });
  // eigener Chip für die nächste Hochschule: kein Filter, sondern zoomt auf Zentrum + Hochschule
  box.append('<span class="chip uni-chip hidden" id="uni-chip" title="Auf Karte zeigen">🎓 ' +
    '<span id="uni-chip-text">Nächste Hochschule</span></span>');
  box.on("click", ".chip[data-key]", function () {
    const key = $(this).data("key");
    hidden[key] = !hidden[key];
    updateLayerVisibility();
  });
  box.on("click", "#uni-chip", showUniOnMap);
}

function initMap() {
  // Karte wie in den Slides (SW 11), Startansicht: ganze Schweiz
  // scrollWheelZoom erst nach Klick in die Karte, sonst zoomt man beim Scrollen der Seite aus Versehen
  map = L.map("map", { preferCanvas: true, scrollWheelZoom: false, zoomControl: false }).setView([46.8, 8.23], 8);
  map.on("click", function () { map.scrollWheelZoom.enable(); });
  map.on("mouseout", function () { map.scrollWheelZoom.disable(); });
  L.control.zoom({ position: "bottomright" }).addTo(map);
  // OSM-Tiles wie in den Slides; minimalistisch gemacht per CSS-Filter (.leaflet-tile-pane)
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(map);
  categories.forEach(function (c) {
    layers[c.key] = L.layerGroup().addTo(map);
  });
}

function initChart() {
  const ctx = document.getElementById("radar").getContext("2d");
  radarChart = new Chart(ctx, {
    type: "radar",
    data: {
      labels: attributes.map(function (c) { return c.label; }),
      datasets: [{
        label: "Teilscore",
        data: attributes.map(function () { return 0; }),
        backgroundColor: "rgba(47, 158, 68, 0.18)",
        borderColor: "rgba(47, 158, 68, 1)",
        pointBackgroundColor: attributes.map(function (c) { return c.color; }),
        pointRadius: 5,
        borderWidth: 2
      }, {
        label: "Deine Priorität",
        data: attributes.map(function () { return 50; }),
        backgroundColor: "rgba(22, 23, 29, 0.03)",
        borderColor: "rgba(22, 23, 29, 0.55)",
        borderDash: [5, 5],
        pointRadius: 0,
        borderWidth: 1.5
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        r: {
          min: 0, max: 100,
          ticks: { stepSize: 25, display: false },
          pointLabels: { font: { size: 13, family: "Inter" } }
        }
      },
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 12, font: { family: "Inter" } } },
        tooltip: {
          callbacks: {
            label: function (item) {
              if (item.datasetIndex === 1) return "Priorität: " + LEVELS[[25, 50, 100].indexOf(item.raw)];
              return "Teilscore: " + item.raw;
            }
          }
        }
      }
    }
  });
}

// Balkendiagramm: Anzahl Orte pro Kategorie im Umkreis vs. Referenz (P99 aller CH-PLZ, gleicher Radius)
function initCountChart() {
  const ctx = document.getElementById("counts").getContext("2d");
  countChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: categories.map(function (c) { return c.label; }),
      datasets: [{
        label: "Orte im Umkreis",
        data: categories.map(function () { return 0; }),
        backgroundColor: categories.map(function (c) { return c.color; }),
        borderRadius: 6
      }, {
        label: "Referenz (Top 1 % der CH-PLZ)",
        data: categories.map(function () { return 0; }),
        backgroundColor: "rgba(22, 23, 29, 0.12)",
        borderRadius: 6
      }]
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { beginAtZero: true, ticks: { precision: 0, font: { family: "Inter" } } },
        y: { ticks: { font: { size: 13, family: "Inter" } } }
      },
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 12, font: { family: "Inter" } } },
        tooltip: {
          callbacks: {
            label: function (item) {
              return item.dataset.label + ": " + Math.round(item.raw).toLocaleString("de-CH");
            }
          }
        }
      }
    }
  });
}

// ---------- Orts- und Adresssuche ----------

function addSuggestion(list, label, detail, location) {
  const item = $('<button type="button" class="search-suggestion" role="option"></button>');
  $("<span>").addClass("search-suggestion-label").text(label).appendTo(item);
  if (detail) $("<span>").addClass("search-suggestion-detail").text(detail).appendTo(item);
  item.data("location", location);
  list.append(item).removeClass("hidden");
}

function suggest(q, input) {
  clearTimeout(suggestTimer);
  const sequence = ++suggestSequence;
  if (suggestLocalRequest) suggestLocalRequest.abort();
  if (suggestAddressRequest) suggestAddressRequest.abort();
  const list = $(input).closest("form").find(".search-suggestions").empty().addClass("hidden");
  if (q.length < 2) return;

  suggestTimer = setTimeout(function () {
    suggestLocalRequest = $.getJSON("/api/search", { q: q }).done(function (json) {
      if (sequence !== suggestSequence) return;
      json.results.forEach(function (r) {
        addSuggestion(list, r.plz + " " + r.name, r.canton, r);
      });
    });

    if (q.length < 3 || /^\d+$/.test(q)) return;
    suggestAddressRequest = $.getJSON("/api/geocode", { q: q }).done(function (json) {
      if (sequence !== suggestSequence) return;
      json.results.forEach(function (r) {
        addSuggestion(list, r.label, "Adresse · geo.admin.ch", r);
      });
    });
  }, 400);
}

function locationLabel(loc) {
  return loc.label || (loc.plz ? loc.plz + " " + loc.name : loc.name);
}

function setSelectedLocation(loc) {
  loc.label = locationLabel(loc);
  selectedLocation = loc;
  $(".search-suggestions").empty().addClass("hidden");
  $("#plz").val(loc.plz || "");
  $("#center-lat").val(loc.lat);
  $("#center-lon").val(loc.lon);
  $("#location-label").val(loc.plz ? "" : loc.label);
  $("#plz-input, #landing-input").val(loc.label);
}

function geocodeAddress(text, callback) {
  setStatus("Suche Adresse …", true);
  $.getJSON("/api/geocode", { q: text })
    .done(function (json) {
      if (json.results.length) {
        callback(json.results[0]);
      } else {
        setStatus("Keine passende Schweizer Adresse gefunden: " + text);
      }
    })
    .fail(function (xhr) {
      setStatus(apiError(xhr, "Adresssuche nicht erreichbar"));
    });
}

// PLZ und Orte bleiben lokal; andere Suchbegriffe werden via geo.admin.ch als Adresse gesucht.
function resolveLocation(text, callback) {
  if (selectedLocation && text === selectedLocation.label) {
    callback(selectedLocation);
    return;
  }

  const postalCode = text.match(/^\s*(\d{4})(?:\s+(.+))?\s*$/);
  if (postalCode && (!postalCode[2] || !/\d/.test(postalCode[2]))) {
    $.getJSON("/api/plz/" + postalCode[1])
      .done(callback)
      .fail(function (xhr) {
        if (xhr.status === 404 && postalCode[2]) {
          geocodeAddress(text, callback);
        } else {
          setStatus(apiError(xhr, "Server nicht erreichbar"));
        }
      });
    return;
  }

  if (/\d/.test(text)) {
    geocodeAddress(text, callback);
    return;
  }

  $.getJSON("/api/search", { q: text })
    .done(function (json) {
      if (!json.results.length) {
        geocodeAddress(text, callback);
        return;
      }
      $.getJSON("/api/plz/" + json.results[0].plz)
        .done(callback)
        .fail(function (xhr) {
          setStatus(apiError(xhr, "Server nicht erreichbar"));
        });
    })
    .fail(function () {
      setStatus("Server nicht erreichbar");
    });
}

// ---------- Score berechnen (POST wie SW 10) ----------

// Dashboard beim ersten Resultat einblenden und hinscrollen
function scrollToEl(selector) {
  $("html, body").animate({ scrollTop: $(selector).offset().top - 24 }, 700);
}

// Schritt 1 -> 2: PLZ prüfen, dann Prioritäten-Seite einblenden
// Fragen, Karte und Charts entstehen erst nach /api/categories
function appReady() {
  if (radarChart) return true;
  setStatus("App lädt noch …", true);
  return false;
}

function goToPrefs() {
  if (!appReady()) return;
  const text = $.trim($("#landing-input").val());
  if (!text) {
    setStatus("Bitte PLZ, Ort oder Adresse eingeben");
    return;
  }
  resolveLocation(text, function (loc) {
    setSelectedLocation(loc);
    setStatus("");
    $("#prefs-place").text(locationLabel(loc) + (loc.canton ? " (" + loc.canton + ")" : ""));
    $("#prefs").removeClass("hidden");
    scrollToEl("#prefs");
  });
}

// Schritt 3: Resultat einblenden (beim ersten Mal Karte/Chart neu ausmessen)
function showDashboard(scroll) {
  if ($("#dashboard").hasClass("hidden")) {
    $("#dashboard").removeClass("hidden");
    map.invalidateSize();
    radarChart.resize();
    countChart.resize();
  }
  if (scroll) scrollToEl("#dashboard");
}

function calculate(scroll) {
  if (!appReady()) return;
  const text = $.trim($("#plz-input").val());
  if (!text) {
    setStatus("Bitte PLZ, Ort oder Adresse eingeben");
    return;
  }
  const sequence = ++scoreSequence;
  resolveLocation(text, function (loc) {
    if (sequence !== scoreSequence) return;
    setSelectedLocation(loc);
    setStatus("Berechne …", true);
    $.post("/api/score", $("#score-form").serialize())
      .done(function (data) {
        if (sequence !== scoreSequence) return;   // inzwischen neu berechnet -> veraltet
        setStatus("");
        lastResult = data;
        showDashboard(scroll);
        renderScore(data);
        loadPois(data);
      })
      .fail(function (xhr) {
        if (sequence !== scoreSequence) return;
        setStatus(apiError(xhr, "Server nicht erreichbar"));
      });
  });
}

function renderScore(data) {
  const loc = data.location;
  const placeLabel = locationLabel(loc);
  $("#score-value").text(data.score);
  $("#score-caption").html("StudiScore für" + '<span class="place">' + esc(placeLabel) +
    (loc.canton ? ' <span class="canton">' + esc(loc.canton) + "</span>" : "") + "</span>");
  $("#prefs-place").text(placeLabel + (loc.canton ? " (" + loc.canton + ")" : ""));

  // Verlaufsbalken: Verlauf über ganze Breite, sichtbar bis zum Score
  const barWidth = $(".bar").width();
  $("#bar-fill").css({ width: data.score + "%", "background-size": barWidth + "px 100%" });
  $("#bar-label").text(data.score >= 8 ? data.score : "");
  if (data.percentile !== null) {
    $("#percentile-text").html('<span class="accent">' + data.percentile + " %</span> der Schweizer PLZ liegen tiefer");
  }

  // KPIs
  const cats = data.categories.slice().sort(function (a, b) { return b.subscore - a.subscore; });
  const best = cats[0], worst = cats[cats.length - 1];
  $("#kpi-total").text(data.total_pois.toLocaleString("de-CH"));
  $("#kpi-total-note").text("auf " + data.area_km2 + " km² (r = " + data.radius + " km)");
  $("#kpi-best").text(best.label);
  $("#kpi-best-note").text("Teilscore " + Math.round(best.subscore));
  if (Math.round(worst.subscore) === Math.round(best.subscore)) {
    $("#kpi-worst").text("keine");
    $("#kpi-worst-note").text("alle Teilscores " + Math.round(worst.subscore));
  } else {
    $("#kpi-worst").text(worst.label);
    $("#kpi-worst-note").text("Teilscore " + Math.round(worst.subscore));
  }

  // Nächste Hochschule (ganze Schweiz, Luftlinie ab gewähltem Zentrum)
  const uni = data.nearest_hochschule;
  if (uni) {
    $("#kpi-uni").text(formatDist(uni.dist));
    $("#kpi-uni-note").html(esc(uni.name) + ' · <a href="#" id="show-uni">auf Karte zeigen</a>');
  } else {
    $("#kpi-uni").text("–");
    $("#kpi-uni-note").text("keine gefunden");
  }

  // Radar-Chart aktualisieren
  radarChart.data.datasets[0].data = data.categories.map(function (c) { return c.subscore; });
  radarChart.data.datasets[1].data = data.categories.map(function (c) { return c.weight * 50; });
  radarChart.update();

  // Balkendiagramm: nur POI-Kategorien (Nähe Hochschule ist eine Distanz, keine Anzahl)
  const counted = data.categories.filter(function (c) { return c.kind === "anzahl"; });
  countChart.data.datasets[0].data = counted.map(function (c) { return c.count; });
  countChart.data.datasets[1].data = counted.map(function (c) { return c.ref; });
  countChart.update();

  // Aufschlüsselung
  const rows = $("#breakdown-rows").empty();
  rows.append('<div class="rows-head"><span class="h-icon"></span><span class="h-name">Kategorie</span>' +
    '<span class="h-prio">Prio</span><span class="h-score">Score</span><span class="h-contrib">Punkte</span></div>');
  data.categories.forEach(function (c) {
    // POI-Kategorie: Anzahl im Umkreis; Nähe Hochschule: Distanz zur nächsten Hochschule
    const detail = c.kind === "distanz" ? formatDist(Math.round(c.dist_km * 1000)) + " entfernt" : c.count + " Orte";
    rows.append(
      '<div class="row">' +
      '<div class="row-icon" style="background:' + c.color + '">' + esc(c.label.charAt(0)) + "</div>" +
      '<div class="row-name"><strong>' + esc(c.label) + "</strong><span>" + detail + "</span></div>" +
      '<div class="row-level">' + levelBars(c.level) + c.level_label + "</div>" +
      '<div class="row-weight">× ' + c.weight + "</div>" +
      ring(c.subscore, c.color) +
      '<div class="row-score">' + Math.round(c.subscore) + "</div>" +
      '<div class="row-contrib"><b>+' + c.contribution.toFixed(1) + "</b> Pkt</div>" +
      "</div>"
    );
  });
  rows.append('<div class="row total"><div class="row-name"><strong>Gesamt-Score</strong>' +
    "<span>gewichteter Mittelwert der Teilscores</span></div>" +
    '<div class="row-contrib"><b>' + data.score + "</b> / 100</div></div>");
}

// ---------- POIs auf der Karte ----------

function loadPois(data) {
  const loc = data.location;
  // Kategorien, die "nicht wichtig" sind, starten ausgeblendet
  data.categories.forEach(function (c) { hidden[c.key] = c.level === 0; });

  const sequence = ++poiSequence;
  $.getJSON("/api/pois", { lat: loc.lat, lon: loc.lon, radius: data.radius }).done(function (json) {
    if (sequence !== poiSequence) return;   // Antwort zu einer älteren Berechnung
    lastPois = json.pois;
    categories.forEach(function (c) { layers[c.key].clearLayers(); });

    json.pois.forEach(function (p) {
      const c = catByKey[p.category];
      let popup = "<strong>" + esc(p.name || AMENITY_LABELS[p.amenity]) + "</strong><br>" +
        AMENITY_LABELS[p.amenity] + " · " + c.label + "<br>" + formatDist(p.dist) + " vom Zentrum";
      if (p.street) popup += "<br>" + esc(p.street);
      if (p.opening_hours) popup += "<br>🕑 " + esc(p.opening_hours);
      popup += websiteLink(p.website);
      L.circleMarker([p.lat, p.lon], {
        radius: 6, color: "#fff", weight: 1.5, fillColor: c.color, fillOpacity: 0.9
      })
        .bindTooltip("<strong>" + esc(p.name || AMENITY_LABELS[p.amenity]) + "</strong><br><span>" +
          AMENITY_LABELS[p.amenity] + " · " + formatDist(p.dist) + "</span>",
          { direction: "top", offset: [0, -6], className: "poi-tooltip" })
        .bindPopup(popup)
        .addTo(layers[p.category]);
    });

    if (centerMarker) map.removeLayer(centerMarker);
    if (radiusCircle) map.removeLayer(radiusCircle);
    radiusCircle = L.circle([loc.lat, loc.lon], {
      radius: data.radius * 1000, color: "#16171d", weight: 1, opacity: 0.5, dashArray: "4 6",
      fillColor: "#16171d", fillOpacity: 0.03, interactive: false  // sonst blockiert der Kreis die Tooltips
    }).addTo(map);
    const centerSource = loc.center_source === "address"
      ? "Adresssuche via geo.admin.ch"
      : (loc.center_source === "osm" ? "Median der OSM-Orte" : "swisstopo");
    centerMarker = L.marker([loc.lat, loc.lon], {
      icon: L.divIcon({ className: "", html: '<div class="center-marker"></div>', iconSize: [18, 18] })
    }).bindPopup("<strong>" + esc(locationLabel(loc)) + "</strong><br>Zentrum (" + centerSource + ")").addTo(map);
    map.fitBounds(radiusCircle.getBounds(), { padding: [10, 10] });

    // Nächste Hochschule: eigener Marker + Luftlinie, unabhängig von Radius und Kategorie-Filter
    if (uniMarker) map.removeLayer(uniMarker);
    if (uniLine) map.removeLayer(uniLine);
    uniMarker = uniLine = null;
    $("#uni-chip").addClass("hidden");
    const uni = data.nearest_hochschule;
    if (uni) {
      // gestrichelte Luftlinie Zentrum -> Hochschule: zeigt die Richtung auch, wenn sie ausserhalb liegt
      uniLine = L.polyline([[loc.lat, loc.lon], [uni.lat, uni.lon]], {
        color: UNI_COLOR, weight: 2.5, opacity: 0.9, dashArray: "6 6"
      })
        .bindTooltip("Luftlinie zur nächsten Hochschule: " + formatDist(uni.dist), { sticky: true, className: "poi-tooltip" })
        .on("click", showUniOnMap)
        .addTo(map);
      $("#uni-chip-text").text("Nächste Hochschule · " + formatDist(uni.dist));
      $("#uni-chip").removeClass("hidden");

      let popup = "<strong>" + esc(uni.name) + "</strong><br>Nächste Hochschule · " +
        formatDist(uni.dist) + " Luftlinie vom Zentrum";
      if (uni.standort && uni.standort !== uni.name) {
        popup += "<br>Standort: " + esc(uni.standort) + " (" + AMENITY_LABELS[uni.amenity] + ")";
      }
      if (uni.street) popup += "<br>" + esc(uni.street);
      popup += websiteLink(uni.website);
      uniMarker = L.marker([uni.lat, uni.lon], {
        icon: L.divIcon({ className: "", html: '<div class="uni-marker">🎓</div>', iconSize: [28, 28] }),
        zIndexOffset: 1000
      })
        .bindTooltip("<strong>" + esc(uni.name) + "</strong><br><span>Nächste Hochschule · " +
          formatDist(uni.dist) + "</span>", { direction: "top", offset: [0, -14], className: "poi-tooltip" })
        .bindPopup(popup)
        .addTo(map);

      // Startansicht: Hochschule mit ins Bild nehmen, wenn sie nicht allzu weit ausserhalb des Radius liegt
      if (uni.dist <= Math.max(3 * data.radius * 1000, 5000)) {
        map.fitBounds(radiusCircle.getBounds().extend(uniMarker.getLatLng()), { padding: [30, 30] });
      }
    }

    updateLayerVisibility();
  }).fail(function (xhr) {
    if (sequence !== poiSequence) return;
    setStatus(apiError(xhr, "Orte für die Karte konnten nicht geladen werden"));
  });
}

// Karte so zoomen, dass Zentrum und nächste Hochschule sichtbar sind
function showUniOnMap() {
  if (!uniMarker || !centerMarker) return;
  scrollToEl("#map-card");
  // Popup erst nach dem Zoomen öffnen: dann schiebt Leaflet (autoPan) die Karte, bis es ganz sichtbar ist
  map.once("moveend", function () { uniMarker.openPopup(); });
  map.fitBounds(L.latLngBounds([centerMarker.getLatLng(), uniMarker.getLatLng()]).extend(radiusCircle.getBounds()),
    { paddingTopLeft: [60, 160], paddingBottomRight: [60, 40], maxZoom: 16 });
}

function updateLayerVisibility() {
  categories.forEach(function (c) {
    if (hidden[c.key]) map.removeLayer(layers[c.key]);
    else layers[c.key].addTo(map);
    $('.chip[data-key="' + c.key + '"]').toggleClass("off", !!hidden[c.key]);
  });
  renderNearest();
}

function renderNearest() {
  const list = $("#nearest").empty();
  const visible = lastPois.filter(function (p) { return !hidden[p.category] && p.name; });
  if (!visible.length) {
    list.append('<li class="muted">–</li>');
    return;
  }
  visible.slice(0, 9).forEach(function (p) {
    list.append(
      "<li><i style=\"background:" + catByKey[p.category].color + "\"></i>" +
      '<div class="n-name"><strong>' + esc(p.name) + "</strong><span>" + AMENITY_LABELS[p.amenity] + "</span></div>" +
      '<span class="n-dist">' + formatDist(p.dist) + "</span></li>"
    );
  });
}

// ---------- Start ----------

$(document).ready(function () {
  $.getJSON("/api/categories", function (json) {
    categories = json.categories;
    attributes = json.attributes;
    categories.forEach(function (c) { catByKey[c.key] = c; });
    buildQuestions();
    buildPrioChips();
    buildLegend();
    initMap();
    initChart();
    initCountChart();
    setStatus("");
  }).fail(function () {
    setStatus("Server nicht erreichbar");
  });

  $("#score-form").submit(function () {
    calculate(false);
    return false; // kein Reload (SW 10)
  });

  // Schritt 1: grosse PLZ-Eingabe
  $("#landing-form").submit(function () {
    goToPrefs();
    return false;
  });
  $(".example").click(function () {
    $("#landing-input").val($(this).data("plz"));
    goToPrefs();
    return false;
  });

  // Schritt 2 -> 3
  // Ort aus Schritt 1 übernehmen, falls er dort nach dem Weiterklicken noch geändert wurde
  $("#show-result").click(function () {
    $("#plz-input").val($("#landing-input").val());
    calculate(true);
  });

  $(document).on("click", "#show-uni", function () {
    showUniOnMap();
    return false;
  });

  // Enter sendet ab; Pfeil nach unten fokussiert den ersten Suchvorschlag.
  $("#plz-input, #landing-input").on("keydown", function (e) {
    if (e.key === "ArrowDown") {
      const first = $(this).closest("form").find(".search-suggestion").first();
      if (first.length) {
        e.preventDefault();
        first.trigger("focus");
      }
    }
    if (e.key === "Escape") {
      $(this).closest("form").find(".search-suggestions").addClass("hidden");
    }
    if (e.key === "Enter") {
      e.preventDefault();
      $(this).closest("form").submit();
    }
  });

  $("#plz-input, #landing-input").on("input", function () {
    const q = $.trim($(this).val());
    if (selectedLocation && q !== selectedLocation.label) selectedLocation = null;
    suggest(q, this);
  }).on("blur", function () {
    const list = $(this).closest("form").find(".search-suggestions");
    setTimeout(function () { list.addClass("hidden"); }, 120);
  });

  $(document).on("mousedown", ".search-suggestion", function (e) {
    e.preventDefault();
  });
  $(document).on("click", ".search-suggestion", function () {
    const location = $(this).data("location");
    const form = $(this).closest("form");
    const input = form.find('input[type="text"]').first();
    if (!location.plz) {
      setSelectedLocation(location);
      setStatus("");
      input.trigger("focus");
      return;
    }
    setStatus("Lade Ort …", true);
    $.getJSON("/api/plz/" + location.plz)
      .done(function (resolved) {
        setSelectedLocation(resolved);
        setStatus("");
        input.trigger("focus");
      })
      .fail(function (xhr) {
        setStatus(apiError(xhr, "Server nicht erreichbar"));
      });
  });

  // Hauptfelder (Schritt 2) geändert -> kompakte Anzeige nachziehen (+ neu rechnen, falls schon Resultat)
  $("#radius").on("input", updateCompact);
  $(document).on("change", "#radius, #questions input", function () {
    updateCompact();
    scheduleRecalc();
  });

  // Kompakte Steuerung im Resultat -> Hauptfelder setzen, neu rechnen
  $("#radius-compact").on("input", function () {
    $("#radius").val($(this).val());
    updateCompact();
  }).on("change", scheduleRecalc);
  $("#prio-chips").on("click", ".prio-chip", function () {
    const key = $(this).data("key");
    const next = (currentLevel(key) + 1) % 3;
    $('input[name="w_' + key + '"][value="' + next + '"]').prop("checked", true);
    updateCompact();
    scheduleRecalc();
  });
});

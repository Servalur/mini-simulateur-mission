/* ===========================================================================
   Carte animée, navire suivi et calendrier de la semaine.

   La semaine montrée est le premier tirage de l'étude Monte Carlo : mêmes date, navires,
   routes et imprévus. Tout vient du paquet Python ; ce fichier choisit seulement quoi
   afficher à l'instant t.
   =========================================================================== */

"use strict";

// Traînée derrière chaque satellite (min) : environ une révolution à 520 km
const TRAINEE_MIN = 95;

// Rayon des symboles à l'écran (pixels), indépendant du zoom
const RAYON_NAVIRE_PX = 4.5;
const RAYON_SATELLITE_PX = 5;
// Un clic à moins de cette distance d'un navire le sélectionne (confortable au doigt)
const DISTANCE_CLIC_PX = 22;

// Agrandissement autour de la zone pour le bouton « Zone » : on voit arriver les passages
const MARGE_ZOOM_ZONE = 2.4;
// Grossissement supplémentaire quand la carte suit un navire
const ZOOM_SUIVI = 1.8;

const MINUTES_PAR_JOUR = 1440;

/* ---------------------------------------------------------------------------
   Création de la carte
   --------------------------------------------------------------------------- */

/**
 * Remet les polygones d'un GeoJSON dans le sens attendu par d3.
 *
 * Le GeoJSON standard (RFC 7946) parcourt le contour extérieur dans le sens inverse des
 * aiguilles d'une montre ; d3, qui travaille sur la sphère, attend l'inverse. Sinon, d3
 * comprend « toute la Terre sauf la zone ». Test : une zone qui couvre plus d'une
 * demi-sphère (aire > 2π stéradians) est forcément retournée.
 * @param {object} geojson - collection de polygones (FeatureCollection)
 */
function orienterPourD3(geojson) {
  const retourner = (anneaux) => anneaux.map((anneau) => anneau.slice().reverse());
  return {
    ...geojson,
    features: geojson.features.map((f) => {
      if (d3.geoArea(f) <= 2 * Math.PI) return f;
      const g = f.geometry;
      const coordinates = g.type === "Polygon" ? retourner(g.coordinates) : g.coordinates.map(retourner);
      return { ...f, geometry: { ...g, coordinates } };
    }),
  };
}

/**
 * Crée la carte : projection équirectangulaire du monde entier, fond, zone surveillée, puis les
 * calques vides, dans l'ordre de superposition. Le zoom agit sur le groupe « monde ».
 * @param {object} terres - terres émergées (GeoJSON) ou null si le fond n'a pas pu être lu
 */
function creerCarte(terres) {
  const svg = d3.select("#svg-carte");
  svg.selectAll("*").remove();
  const { width: largeur, height: hauteur } = svg.node().getBoundingClientRect();
  svg.attr("viewBox", `0 0 ${largeur} ${hauteur}`);

  // Le monde (360° × 180°) occupe toute la largeur, centré verticalement
  const projection = d3.geoEquirectangular().scale(largeur / (2 * Math.PI)).translate([largeur / 2, hauteur / 2]);
  const chemin = d3.geoPath(projection);
  const zone = etat.config.scenario.zone;

  // Les cases colorées sont découpées selon le contour de la zone
  svg.append("defs").append("clipPath").attr("id", "decoupe-zone").append("path").attr("d", chemin(zone));

  const monde = svg.append("g");
  monde.append("path").attr("class", "graticule").attr("d", chemin(d3.geoGraticule().step([10, 10])()));
  if (terres) monde.append("path").attr("class", "terre").attr("d", chemin(terres));
  const calques = { cases: monde.append("g").attr("clip-path", "url(#decoupe-zone)") };
  monde.append("path").attr("class", "zone").attr("d", chemin(zone));
  for (const nom of ["traces", "empreintes", "route", "navires", "satellites"]) calques[nom] = monde.append("g");
  // Anneau et étiquette du navire sélectionné
  calques.selection = monde.append("g").attr("class", "selection").attr("hidden", true);
  calques.selection.append("circle");
  calques.selection.append("text");

  // Zoom et déplacement (molette, pincement, glisser). Les symboles gardent leur taille à l'écran.
  const hautMonde = hauteur / 2 - largeur / 4;
  const zoom = d3.zoom()
    .scaleExtent([1, 60])
    .translateExtent([[0, Math.min(0, hautMonde)], [largeur, Math.max(hauteur, hauteur - hautMonde)]])
    .on("zoom", (evenement) => {
      // Un geste de l'utilisateur (et non un recentrage automatique) arrête le suivi du navire
      if (evenement.sourceEvent && etat.suivi) changerSuivi(false);
      monde.attr("transform", evenement.transform);
      etat.carte.echelle = evenement.transform.k;
      ajusterTailleSymboles();
    });
  svg.call(zoom).on("dblclick.zoom", null);
  svg.on("click", (evenement) => selectionnerNavireProche(d3.pointer(evenement, svg.node())));

  etat.carte = { svg, monde, projection, chemin, calques, zoom, largeur, hauteur, terres, echelle: 1 };
  cadrerZone(false);
}

/** Cadre la carte sur la zone surveillée, élargie pour voir arriver les satellites. */
function cadrerZone(avecTransition) {
  const { svg, zoom, chemin, largeur, hauteur } = etat.carte;
  const [[x0, y0], [x1, y1]] = chemin.bounds(etat.config.scenario.zone);
  const k = Math.min(largeur / ((x1 - x0) * MARGE_ZOOM_ZONE), hauteur / ((y1 - y0) * MARGE_ZOOM_ZONE));
  etat.carte.echelleZone = k;
  const transformation = d3.zoomIdentity
    .translate(largeur / 2 - (k * (x0 + x1)) / 2, hauteur / 2 - (k * (y0 + y1)) / 2)
    .scale(k);
  (avecTransition ? svg.transition().duration(600) : svg).call(zoom.transform, transformation);
}

/** Montre le monde entier. */
function cadrerMonde() {
  etat.carte.svg.transition().duration(600).call(etat.carte.zoom.transform, d3.zoomIdentity);
}

/** Rayons divisés par le zoom : les symboles gardent la même taille à l'écran. */
function ajusterTailleSymboles() {
  if (!etat.carte) return;
  const { calques, echelle: k } = etat.carte;
  calques.navires.selectAll("circle").attr("r", RAYON_NAVIRE_PX / k);
  calques.satellites.selectAll("circle").attr("r", RAYON_SATELLITE_PX / k);
  calques.route.selectAll("circle").attr("r", 2.4 / k);
  calques.selection.select("circle").attr("r", 9 / k);
  calques.selection.select("text").attr("font-size", 13 / k).attr("dx", 13 / k).attr("dy", 4 / k).attr("stroke-width", 3 / k);
}

/* ---------------------------------------------------------------------------
   Positions et âge de l'information à l'instant t
   --------------------------------------------------------------------------- */

/** Ramène une longitude entre −180° et 180°. */
const longitudeNormale = (lon) => ((lon + 540) % 360) - 180;

/**
 * Position d'un satellite. Tous suivent la même trajectoire de référence, avec chacun une
 * avance et un écart de longitude calculés par le paquet (voir animation.py). Entre deux points
 * de cette trajectoire (un par minute), on interpole en ligne droite.
 * @param {object} s - satellite (decalage_min, ecart_lon_deg)
 * @param {number} t - instant (min)
 * @returns {number[]} [longitude, latitude] en degrés
 */
function positionSatellite(s, t) {
  const { trace, pas_affichage_s: pas_s } = etat.animation;
  const indice = Math.max(0, (t + s.decalage_min) / (pas_s / 60));
  const i0 = Math.min(Math.floor(indice), trace.lat.length - 2);
  const fraction = indice - i0;
  // Passage de l'antiméridien (±180°) : on prend le plus court chemin
  const ecartLon = longitudeNormale(trace.lon[i0 + 1] - trace.lon[i0]);
  return [
    longitudeNormale(trace.lon[i0] + fraction * ecartLon + s.ecart_lon_deg),
    trace.lat[i0] + fraction * (trace.lat[i0 + 1] - trace.lat[i0]),
  ];
}

/** Rang de l'étape de route en cours à l'instant t. */
function rangEtape(navire, t) {
  let rang = 0;
  while (rang + 1 < navire.etapes.length && navire.etapes[rang + 1][0] <= t) rang += 1;
  return rang;
}

/**
 * Position d'un navire : interpolation entre ses points de passage, comme dans navires.py.
 * @returns {number[]} [longitude, latitude] en degrés
 */
function positionNavire(navire, t) {
  const rang = rangEtape(navire, t);
  const [t0, lat0, lon0] = navire.etapes[rang];
  const suivante = navire.etapes[rang + 1];
  if (!suivante) return [lon0, lat0];
  const fraction = (t - t0) / (suivante[0] - t0);
  return [lon0 + fraction * (suivante[2] - lon0), lat0 + fraction * (suivante[1] - lat0)];
}

/**
 * Âge de l'information : 0 si l'objet (navire ou case) est vu à l'instant t, sinon le temps
 * écoulé depuis la fin de son dernier passage, ou null s'il n'a pas encore été vu.
 * @param {number[][]} acces - passages [début, fin] en minutes, dans l'ordre
 */
function ageInformation(acces, t) {
  let age = null;
  for (const [debut, fin] of acces) {
    if (debut > t) break;
    age = t < fin ? 0 : t - fin;
  }
  return age;
}

/** Délai utile du scénario affiché (min) : au-delà, l'information est périmée. */
const delaiUtile = () => (etat.parametres?.delai_acces_h ?? etat.config.scenario.delai_acces_h) * 60;

/** Couleur d'un navire ou d'une case selon l'âge de l'information. */
function couleurAge(age) {
  if (age === null) return couleurCss("--jamais-vu");
  if (age === 0) return couleurCss("--vu");
  return couleurCss(age <= delaiUtile() ? "--vu-recent" : "--perime");
}

/* ---------------------------------------------------------------------------
   Dessin de la semaine animée
   --------------------------------------------------------------------------- */

/** Nombre d'orbites de l'animation (elles sont numérotées à partir de 0). */
const nombrePlansAnimation = () => 1 + d3.max(etat.animation.satellites, (s) => s.plan);

/** Navire sélectionné, ou null. */
const navireChoisi = () => etat.animation?.navires.find((n) => n.numero === etat.navire) ?? null;

/** Prépare les symboles d'une nouvelle constellation ; leur position est mise à jour à chaque image. */
function dessinerAnimation() {
  const a = etat.animation;
  const { calques, projection } = etat.carte;
  const nombrePlans = nombrePlansAnimation();
  const couleur = (s) => (s.en_panne ? couleurCss("--panne") : couleurPlan(s.plan, nombrePlans));

  calques.traces.selectAll("path").data(a.satellites).join("path").attr("class", "trace").attr("stroke", couleur);
  // Un satellite en panne n'a pas d'empreinte : il passe sans rien voir
  calques.empreintes.selectAll("path").data(a.satellites.filter((s) => !s.en_panne)).join("path")
    .attr("class", "empreinte").attr("stroke", couleur).attr("fill", couleur);
  calques.satellites.selectAll("circle").data(a.satellites).join("circle").attr("class", "satellite").attr("fill", couleur);
  calques.navires.selectAll("circle").data(a.navires).join("circle").attr("class", "navire");

  const cote = a.cases.taille_deg;
  calques.cases.selectAll("rect").data(a.cases.liste).join("rect").attr("class", "case-zone")
    .attr("x", (c) => projection([c.lon, 0])[0])
    .attr("y", (c) => projection([0, c.lat + cote])[1])
    .attr("width", projection([cote, 0])[0] - projection([0, 0])[0])
    .attr("height", projection([0, 0])[1] - projection([0, cote])[1]);

  $("curseur-temps").max = a.duree_h * 60;
  remplirListeNavires();
  dessinerRoute();
  dessinerCalendrier();
  ajusterTailleSymboles();
  afficherLegendeCarte();
  colorerZoneSemaine();
  afficherInstant();
}

/** Mode « bilan de la semaine » : couleur fixe selon le plus long trou de chaque case. */
function colorerZoneSemaine() {
  const mode = $("couleur-zone").value;
  etat.carte.calques.cases.attr("hidden", mode === "aucune" ? true : null);
  if (mode !== "semaine") return;
  const limite = limiteTrou();
  // Vert franc à zéro, neutre à la limite, rouge franc au double de la limite
  const echelle = d3.scaleLinear().domain([0, limite, limite, 2 * limite]).clamp(true)
    .range([couleurCss("--vu"), couleurCss("--vu-recent"), couleurCss("--perime"), couleurCss("--non-conforme")]);
  etat.carte.calques.cases.selectAll("rect").attr("fill", (c) => echelle(c.trou_max_min));
}

/** Limite de l'objectif « plus long trou » (min), lue dans les exigences. */
const limiteTrou = () => etat.config.exigences.find((e) => e.metrique === "trou_max_p95_h").seuil * 60;

/** Redessine la carte, le calendrier et la fiche du navire à l'instant etat.temps_min. */
function afficherInstant() {
  const a = etat.animation;
  if (!a || !etat.carte) return;
  const t = etat.temps_min;
  const { calques, chemin, projection } = etat.carte;

  // Satellites : position, traînée sur la dernière révolution, empreinte au sol
  calques.satellites.selectAll("circle").each(function (s) {
    const [x, y] = projection(positionSatellite(s, t));
    this.setAttribute("cx", x);
    this.setAttribute("cy", y);
  });
  calques.traces.selectAll("path").attr("d", (s) => {
    const points = [];
    for (let k = Math.max(0, t - TRAINEE_MIN); k < t; k += 1) points.push(positionSatellite(s, k));
    points.push(positionSatellite(s, t));
    return chemin({ type: "LineString", coordinates: points });
  });
  const cercle = d3.geoCircle().radius(a.rayon_empreinte_deg);
  calques.empreintes.selectAll("path").attr("d", (s) => chemin(cercle.center(positionSatellite(s, t))()));

  // Couleur de la zone selon l'âge de l'information, et des navires de la même façon
  if ($("couleur-zone").value === "instant") {
    calques.cases.selectAll("rect").attr("fill", (c) => couleurAge(ageInformation(c.acces_min, t)));
  }
  let vus = 0;
  let perimes = 0;
  calques.navires.selectAll("circle").each(function (navire) {
    const age = ageInformation(navire.acces_min, t);
    if (age === 0) vus += 1;
    if (age === null || age > delaiUtile()) perimes += 1;
    const [x, y] = projection(positionNavire(navire, t));
    this.setAttribute("cx", x);
    this.setAttribute("cy", y);
    this.setAttribute("fill", couleurAge(age));
  });

  // Repère de l'instant dans le calendrier, curseur de temps et horloge
  placerRepereCalendrier(t);
  $("curseur-temps").value = Math.round(t);
  const date = new Date(new Date(a.date_debut).getTime() + t * 60000).toLocaleString("fr-FR", {
    weekday: "long", hour: "2-digit", minute: "2-digit", timeZone: "UTC",
  });
  $("horloge").innerHTML = `<strong>${jourEtHeure(t)}</strong> (${date} UTC). ` +
    `${pluriel(vus, "navire")} sur ${a.navires.length} ${vus > 1 ? "vus" : "vu"} en ce moment, ` +
    `${perimes} sans nouvelles depuis plus de ${dureeLisible(delaiUtile())}.`;

  afficherFicheNavire(t);
}

/** Instant écrit « Jour 3, 14 h 05 » : jours et heures écoulés depuis le début de la semaine. */
function jourEtHeure(t) {
  const jour = Math.min(Math.floor(t / MINUTES_PAR_JOUR), Math.ceil((etat.animation.duree_h * 60) / MINUTES_PAR_JOUR) - 1);
  const reste = Math.round(t - jour * MINUTES_PAR_JOUR);
  return `Jour ${jour + 1}, ${Math.floor(reste / 60)} h ${String(reste % 60).padStart(2, "0")}`;
}

/** Légende de la carte. */
function afficherLegendeCarte() {
  const a = etat.animation;
  const delai = dureeLisible(delaiUtile());
  const pannes = a.satellites.filter((s) => s.en_panne).length;
  const pastille = (couleur, texte) => `<span><i class="pastille" style="background:var(${couleur})"></i>${texte}</span>`;
  const semaine = $("couleur-zone").value === "semaine";
  $("legende-carte").innerHTML = `
    ${pastille("--vu", "Vu en ce moment")}
    ${pastille("--vu-recent", `Vu il y a moins de ${delai}`)}
    ${pastille("--perime", `Pas vu depuis plus de ${delai}`)}
    ${semaine ? `<span>Zone : verte si jamais plus de ${dureeLisible(limiteTrou())} sans passage dans la semaine, rouge sinon</span>` : ""}
    <span><i class="pastille cercle"></i>Ce que voit un satellite</span>
    ${pannes ? `<span><i class="pastille" style="background:var(--panne)"></i>${pluriel(pannes, "satellite")} en panne</span>` : ""}`;
}

/* ---------------------------------------------------------------------------
   Navire sélectionné
   --------------------------------------------------------------------------- */

/** Remplit la liste des navires (même nombre pour toutes les constellations). */
function remplirListeNavires() {
  const liste = $("liste-navires");
  const numeros = etat.animation.navires.map((n) => n.numero);
  if (liste.options.length !== numeros.length + 1) {
    liste.innerHTML = `<option value="">Aucun</option>` + numeros.map((n) => `<option value="${n}">Navire ${n}</option>`).join("");
  }
  if (!numeros.includes(etat.navire)) etat.navire = null;
  liste.value = etat.navire ?? "";
}

/** Sélectionne le navire le plus proche d'un clic, s'il y en a un à portée. */
function selectionnerNavireProche([x, y]) {
  const a = etat.animation;
  if (!a) return;
  const transformation = d3.zoomTransform(etat.carte.svg.node());
  const distance = (n) => {
    const [px, py] = transformation.apply(etat.carte.projection(positionNavire(n, etat.temps_min)));
    return Math.hypot(px - x, py - y);
  };
  const proche = d3.least(a.navires, distance);
  if (proche && distance(proche) <= DISTANCE_CLIC_PX) choisirNavire(proche.numero);
}

/** Sélectionne un navire (ou aucun, avec null) et recentre la carte sur lui. */
function choisirNavire(numero) {
  etat.navire = numero;
  $("liste-navires").value = numero ?? "";
  changerSuivi(numero !== null);
  dessinerRoute();
  dessinerCalendrier();
  ajusterTailleSymboles();
  afficherInstant();
}

/** Active ou arrête le recentrage de la carte sur le navire. */
function changerSuivi(actif) {
  etat.suivi = actif;
  $("suivre").checked = actif;
}

/** Trace la route du navire sélectionné, et un point à chaque endroit où il a été repéré. */
function dessinerRoute() {
  const { calques, chemin, projection } = etat.carte;
  const navire = navireChoisi();
  calques.selection.attr("hidden", navire ? null : true);
  const fin = etat.animation.duree_h * 60;
  // Route sur la semaine : points de passage, coupés à la fin de la fenêtre simulée
  const points = navire && navire.etapes.length > 1
    ? [...navire.etapes.filter(([t]) => t < fin).map(([, lat, lon]) => [lon, lat]), positionNavire(navire, fin)]
    : [];
  // Lignes droites sur la carte (et non grands cercles) : c'est ainsi que le navire se déplace
  const droite = d3.line((p) => projection(p)[0], (p) => projection(p)[1]);
  calques.route.selectAll("path").data(points.length ? [points] : []).join("path")
    .attr("class", "route").attr("d", droite);
  calques.route.selectAll("circle").data(points.length ? navire.acces_min : []).join("circle")
    .attr("class", "repere-route")
    .attr("cx", ([debut]) => projection(positionNavire(navire, debut))[0])
    .attr("cy", ([debut]) => projection(positionNavire(navire, debut))[1]);
}

const DIRECTIONS = ["nord", "nord-est", "est", "sud-est", "sud", "sud-ouest", "ouest", "nord-ouest"];

/** Met à jour la fiche du navire sélectionné et recentre la carte si le suivi est actif. */
function afficherFicheNavire(t) {
  const navire = navireChoisi();
  $("fiche-navire").hidden = !navire;
  $("invitation-navire").hidden = Boolean(navire);
  if (!navire) return;

  const [lon, lat] = positionNavire(navire, t);
  const [x, y] = etat.carte.projection([lon, lat]);
  const { selection } = etat.carte.calques;
  selection.select("circle").attr("cx", x).attr("cy", y);
  selection.select("text").attr("x", x).attr("y", y).text(`Navire ${navire.numero}`);

  const [, , , vitesse, cap] = navire.etapes[rangEtape(navire, t)];
  const age = ageInformation(navire.acces_min, t);
  const prochain = navire.acces_min.find(([debut]) => debut > t);
  const [debutTrou, finTrou] = navire.trou_max_min;

  // Première ligne : l'état du navire, avec la même couleur que sur la carte
  const perime = age === null || age > delaiUtile();
  $("navire-etat").className = `navire-etat ${age === 0 ? "vu" : perime ? "perime" : "recent"}`;
  $("navire-etat").textContent = age === 0 ? "Vu en ce moment"
    : age === null ? "Pas encore vu cette semaine" : `Vu il y a ${dureeLisible(age)}`;

  const position = `${nombreFr(Math.abs(lat), 1)}° ${lat >= 0 ? "N" : "S"}, ${nombreFr(Math.abs(lon), 1)}° ${lon >= 0 ? "E" : "O"}`;
  const mouvement = vitesse === 0 ? "immobile"
    : `${nombreFr(vitesse, 0)} nœuds vers ${/^[eo]/.test(DIRECTIONS[Math.round(cap / 45) % 8]) ? "l'" : "le "}${DIRECTIONS[Math.round(cap / 45) % 8]}`;
  const lignes = [
    ["Prochain passage", prochain ? `dans ${dureeLisible(prochain[0] - t)}` : "aucun avant la fin de la semaine"],
    ["Position", position],
    ["Mouvement", mouvement],
    ["Sur la semaine", `repéré ${navire.nombre_acces} fois${navire.distance_km ? `, ${nombreFr(navire.distance_km, 0)} km parcourus` : ""}`],
    ["Plus long trou", `${dureeLisible(finTrou - debutTrou)}, ${jourEtHeure(debutTrou).toLowerCase()}`],
  ];
  $("navire-details").innerHTML = lignes.map(([nom, valeur]) => `<div><dt>${nom}</dt><dd>${valeur}</dd></div>`).join("");
  $("faire-bouger").hidden = navire.distance_km > 0;

  if (etat.suivi) {
    const { svg, zoom, largeur, hauteur, echelleZone } = etat.carte;
    const k = Math.max(etat.carte.echelle, echelleZone * ZOOM_SUIVI);
    svg.call(zoom.transform, d3.zoomIdentity.translate(largeur / 2 - k * x, hauteur / 2 - k * y).scale(k));
  }
}

/* ---------------------------------------------------------------------------
   Calendrier de la semaine : une ligne par jour, vert quand on est vu
   --------------------------------------------------------------------------- */

const calendrier = { x: null, hauteurLigne: 15, ecartLigne: 4, haut: 4, gauche: 46, droite: 14 };

/** Coupe un intervalle [début, fin] en morceaux qui tiennent chacun sur un jour. */
function decouperParJour([debut, fin]) {
  const morceaux = [];
  for (let jour = Math.floor(debut / MINUTES_PAR_JOUR); jour * MINUTES_PAR_JOUR < fin; jour += 1) {
    const origine = jour * MINUTES_PAR_JOUR;
    const [a, b] = [Math.max(debut, origine) - origine, Math.min(fin, origine + MINUTES_PAR_JOUR) - origine];
    if (b > a) morceaux.push({ jour, debut: a, fin: b });
  }
  return morceaux;
}

/** Ordonnée du haut de la ligne d'un jour (pixels). */
const ordonneeJour = (jour) => calendrier.haut + jour * (calendrier.hauteurLigne + calendrier.ecartLigne);

/**
 * Dessine le calendrier du navire sélectionné, ou celui de toute la zone (au moins un navire vu).
 * Une ligne par jour : si les passages ont lieu aux mêmes heures, les barres s'alignent.
 */
function dessinerCalendrier() {
  const a = etat.animation;
  const navire = navireChoisi();
  const { acces_min: acces, trou_max_min: trou } = navire ?? a.zone_vue;
  const jours = Math.ceil((a.duree_h * 60) / MINUTES_PAR_JOUR);
  const { hauteurLigne, gauche, droite } = calendrier;

  const svg = d3.select("#svg-calendrier");
  svg.selectAll("*").remove();
  const largeur = svg.node().getBoundingClientRect().width;
  if (largeur === 0) return;                 // calendrier caché : redessiné à son retour
  const hauteur = ordonneeJour(jours) + 22;
  svg.attr("viewBox", `0 0 ${largeur} ${hauteur}`).attr("height", hauteur);
  const x = d3.scaleLinear().domain([0, MINUTES_PAR_JOUR]).range([gauche, largeur - droite]);
  calendrier.x = x;

  // Hachures du plus long trou
  svg.append("defs").append("pattern")
    .attr("id", "hachures").attr("width", 6).attr("height", 6)
    .attr("patternUnits", "userSpaceOnUse").attr("patternTransform", "rotate(45)")
    .append("rect").attr("width", 2.5).attr("height", 6).attr("fill", couleurCss("--non-conforme"));

  const lignes = d3.range(jours);
  svg.append("g").selectAll("rect").data(lignes).join("rect").attr("class", "calendrier-fond")
    .attr("x", x(0)).attr("width", x(MINUTES_PAR_JOUR) - x(0)).attr("y", ordonneeJour).attr("height", hauteurLigne);
  svg.append("g").selectAll("text").data(lignes).join("text").attr("class", "calendrier-jour")
    .attr("x", 0).attr("y", (jour) => ordonneeJour(jour) + 12).text((jour) => `Jour ${jour + 1}`);

  const barres = (classe, morceaux) => svg.append("g").selectAll("rect").data(morceaux).join("rect").attr("class", classe)
    .attr("x", (m) => x(m.debut)).attr("width", (m) => Math.max(1.5, x(m.fin) - x(m.debut)))
    .attr("y", (m) => ordonneeJour(m.jour)).attr("height", hauteurLigne);
  barres("calendrier-trou", decouperParJour(trou));
  barres("calendrier-vu", acces.flatMap(decouperParJour));

  svg.append("g").attr("class", "axe").attr("transform", `translate(0, ${ordonneeJour(jours) - 2})`)
    .call(d3.axisBottom(x).tickValues(d3.range(0, MINUTES_PAR_JOUR + 1, largeur < 480 ? 360 : 180))
      .tickFormat((m) => `${m / 60} h`).tickSizeOuter(0));
  svg.append("line").attr("class", "calendrier-repere");

  // Cliquer ou glisser déplace l'instant affiché
  const deplacer = (evenement) => {
    const [px, py] = d3.pointer(evenement, svg.node());
    const jour = Math.max(0, Math.min(jours - 1, Math.floor((py - calendrier.haut) / (hauteurLigne + calendrier.ecartLigne))));
    allerA(jour * MINUTES_PAR_JOUR + Math.max(0, Math.min(MINUTES_PAR_JOUR - 1, x.invert(px))));
  };
  svg.on("pointerdown", (evenement) => { svg.node().setPointerCapture(evenement.pointerId); deplacer(evenement); })
    .on("pointermove", (evenement) => { if (evenement.buttons) deplacer(evenement); });

  $("titre-calendrier").textContent = navire
    ? `Quand le navire ${navire.numero} est-il vu ?` : "Quand voit-on au moins un navire ?";
  $("legende-calendrier").innerHTML = `
    <span><i class="pastille carre" style="background:var(--vu)"></i>Vu</span>
    <span><i class="pastille carre hachures"></i>Plus long trou : ${dureeLisible(trou[1] - trou[0])}, ${jourEtHeure(trou[0]).toLowerCase()}</span>
    <button type="button" class="lien" id="aller-au-trou">Voir ce moment</button>`;
  $("aller-au-trou").onclick = () => allerA((trou[0] + trou[1]) / 2);
}

/** Place le trait vertical de l'instant courant sur la ligne de son jour. */
function placerRepereCalendrier(t) {
  if (!calendrier.x) return;
  const jour = Math.min(Math.floor(t / MINUTES_PAR_JOUR), Math.ceil((etat.animation.duree_h * 60) / MINUTES_PAR_JOUR) - 1);
  const abscisse = calendrier.x(t - jour * MINUTES_PAR_JOUR);
  d3.select("#svg-calendrier .calendrier-repere").attr("x1", abscisse).attr("x2", abscisse)
    .attr("y1", ordonneeJour(jour) - 3).attr("y2", ordonneeJour(jour) + calendrier.hauteurLigne + 3);
}

/* ---------------------------------------------------------------------------
   Lecture de l'animation
   --------------------------------------------------------------------------- */

let derniereImage = null;   // horodatage de l'image précédente (ms), pour mesurer le temps écoulé

/** Une image de l'animation : avance l'instant selon la vitesse choisie, puis redessine. */
function image(horodatage) {
  if (!etat.enLecture) { derniereImage = null; return; }
  if (derniereImage !== null && etat.animation && !$("vue-carte").hidden) {
    // Au plus un quart de seconde à la fois : pas de saut après une pause du navigateur
    const secondes = Math.min(0.25, (horodatage - derniereImage) / 1000);
    etat.temps_min = (etat.temps_min + secondes * Number($("vitesse").value)) % (etat.animation.duree_h * 60);
    afficherInstant();
  }
  derniereImage = horodatage;
  requestAnimationFrame(image);
}

/** Démarre ou arrête l'animation. */
function basculerLecture(enLecture) {
  const demarre = enLecture && !etat.enLecture;
  etat.enLecture = enLecture;
  $("lecture").textContent = enLecture ? "Pause" : "Lecture";
  $("lecture").setAttribute("aria-pressed", String(enLecture));
  if (demarre) requestAnimationFrame(image);
}

/** Place l'animation à un instant donné (min). */
function allerA(t) {
  if (!etat.animation) return;
  etat.temps_min = Math.max(0, Math.min(t, etat.animation.duree_h * 60));
  afficherInstant();
}

/** Branche les commandes de la carte, une fois au démarrage. */
function preparerCarte() {
  $("zoom-zone").addEventListener("click", () => { changerSuivi(false); cadrerZone(true); });
  $("zoom-monde").addEventListener("click", () => { changerSuivi(false); cadrerMonde(); });
  $("couleur-zone").addEventListener("change", () => { colorerZoneSemaine(); afficherLegendeCarte(); afficherInstant(); });
  $("lecture").addEventListener("click", () => basculerLecture(!etat.enLecture));
  $("curseur-temps").addEventListener("input", (evenement) => allerA(Number(evenement.target.value)));
  $("liste-navires").addEventListener("change", (evenement) => choisirNavire(Number(evenement.target.value) || null));
  $("suivre").addEventListener("change", (evenement) => { changerSuivi(evenement.target.checked); afficherInstant(); });
  $("quitter-navire").addEventListener("click", () => { choisirNavire(null); cadrerZone(true); });
  $("faire-bouger").addEventListener("click", () => {
    $("navires-mobiles").checked = true;
    mettreAJourFormulaire();
    lancer();
  });
}

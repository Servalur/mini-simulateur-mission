/* ===========================================================================
   Onglet Comprendre : schémas « étoile » et « delta », et vocabulaire.

   Les deux globes et les deux cadrans sont des SCHÉMAS : ils illustrent la définition de
   chaque répartition (orbites tous les 180°/p ou 360°/p). Les durées de trou écrites dessous,
   elles, sont des résultats du simulateur, lus dans la synthèse de la grille.
   =========================================================================== */

"use strict";

// Orbites dessinées : quasi polaires comme dans le simulateur, à une hauteur très exagérée
const INCLINAISON_SCHEMA_DEG = 97.5;
const RAYON_ORBITE_SCHEMA = 1.3;      // en rayons terrestres (en réalité, environ 1,08)
const SATELLITES_SCHEMA = 3;          // satellites dessinés sur chaque orbite
const TOUR_SCHEMA_S = 14;             // durée d'un tour à l'écran (s)
// Point de vue : au-dessus du pôle Nord, là où toutes les orbites se croisent. C'est de là que
// l'on voit le mieux la différence : branches régulières (étoile) ou branches doublées (delta).
// La longitude choisie place l'orbite n° 1 en haut du dessin, comme 0 h en haut du cadran.
const VUE = { longitude: 180, latitude: 90 };

// Repères autour du globe, en centièmes de rayon terrestre (le globe dessiné a un rayon de 100)
const RAYON_NUMERO = 152;             // distance du centre aux numéros des orbites
const RAYON_ROTATION = 176;           // distance du centre à la flèche qui montre la rotation

// Nombre de satellites par orbite et altitude des résultats cités sous les schémas
const REFERENCE_SCHEMA = { satellites_par_plan: 3, altitude_km: 520 };

const RAD = Math.PI / 180;

/** Angles des orbites autour de la Terre (degrés) : un demi-tour ou un tour complet, à parts égales. */
const anglesOrbites = (nombre, etalement) => d3.range(nombre).map((j) => (j * etalement) / nombre);

/**
 * Projette un point d'une orbite sur l'écran (vue de loin, comme une photo de la Terre).
 * @param {number} angle - orientation de l'orbite autour de la Terre (degrés)
 * @param {number} position - position sur l'orbite (degrés depuis l'équateur)
 * @returns {{x: number, y: number, cache: boolean}} coordonnées en rayons terrestres ; cache =
 *   le point est derrière la Terre
 */
function projeterSchema(angle, position) {
  const [o, u, i] = [angle * RAD, position * RAD, INCLINAISON_SCHEMA_DEG * RAD];
  const p = [
    Math.cos(o) * Math.cos(u) - Math.sin(o) * Math.sin(u) * Math.cos(i),
    Math.sin(o) * Math.cos(u) + Math.cos(o) * Math.sin(u) * Math.cos(i),
    Math.sin(u) * Math.sin(i),
  ].map((c) => c * RAYON_ORBITE_SCHEMA);
  const [a, e] = [VUE.longitude * RAD, VUE.latitude * RAD];
  const x = -Math.sin(a) * p[0] + Math.cos(a) * p[1];
  const y = -(-Math.sin(e) * Math.cos(a) * p[0] - Math.sin(e) * Math.sin(a) * p[1] + Math.cos(e) * p[2]);
  const profondeur = Math.cos(e) * Math.cos(a) * p[0] + Math.cos(e) * Math.sin(a) * p[1] + Math.sin(e) * p[2];
  return { x, y, cache: profondeur < 0 && Math.hypot(x, y) < 1 };
}

/**
 * Point placé autour du globe, vu du pôle, dans la direction d'une orbite.
 * @param {number} angle - orientation autour de la Terre (degrés)
 * @param {number} rayon - distance au centre du dessin
 * @returns {[number, number]} coordonnées x et y sur le dessin
 */
function autourDuGlobe(angle, rayon) {
  const a = (angle - VUE.longitude) * RAD;
  return [Math.sin(a) * rayon, Math.cos(a) * rayon];
}

/**
 * Montre comment les orbites sont orientées : un numéro au départ de chacune (là où ses
 * satellites franchissent l'équateur vers le nord), et une flèche qui balaie l'étalement.
 * C'est cette rotation qui vaut un demi-tour ou un tour complet, pas le trajet des satellites.
 */
function dessinerRotation(svg, nombre, etalement) {
  // Un tour complet s'arrête un peu avant son départ, sinon la pointe toucherait le début
  const fin = etalement === 360 ? 346 : etalement;
  const arc = d3.range(0, fin + 1, 2).map((angle) => autourDuGlobe(angle, RAYON_ROTATION));
  svg.append("path").attr("class", "globe-rotation").attr("d", d3.line()(arc));
  // Pointe de la flèche : un triangle posé au bout de l'arc, dans le sens de la rotation
  svg.append("path").attr("class", "globe-pointe").attr("d", `M${[
    autourDuGlobe(fin + 5, RAYON_ROTATION), autourDuGlobe(fin - 1, RAYON_ROTATION - 8), autourDuGlobe(fin - 1, RAYON_ROTATION + 8),
  ].join("L")}Z`);

  const numeros = svg.append("g").selectAll("g").data(anglesOrbites(nombre, etalement)).join("g")
    .attr("class", "globe-numero").attr("transform", (angle) => `translate(${autourDuGlobe(angle, RAYON_NUMERO)})`);
  numeros.append("circle").attr("r", 14).attr("fill", (_, plan) => couleurPlan(plan, nombre));
  numeros.append("text").attr("text-anchor", "middle").attr("dy", "0.35em").text((_, plan) => plan + 1);
}

/** Dessine un globe, ses orbites et leur orientation. Les satellites sont placés ensuite par animerSchemas. */
function dessinerGlobe(id, nombre, etalement) {
  const svg = d3.select(id);
  svg.selectAll("*").remove();
  const rayon = 100;
  svg.attr("viewBox", "-190 -190 380 380");

  const projection = d3.geoOrthographic().scale(rayon).translate([0, 0]).rotate([-VUE.longitude, -VUE.latitude]);
  const chemin = d3.geoPath(projection);
  svg.append("circle").attr("class", "globe-mer").attr("r", rayon);
  if (etat.carte?.terres) svg.append("path").attr("class", "terre").attr("d", chemin(etat.carte.terres));

  const ligne = d3.line((p) => p.x * rayon, (p) => p.y * rayon).defined((p) => !p.cache);
  anglesOrbites(nombre, etalement).forEach((angle, plan) => {
    const points = d3.range(0, 361, 3).map((position) => projeterSchema(angle, position));
    svg.append("path").attr("class", "globe-orbite").attr("stroke", couleurPlan(plan, nombre)).attr("d", ligne(points));
  });
  dessinerRotation(svg, nombre, etalement);
  const satellites = anglesOrbites(nombre, etalement).flatMap((angle, plan) =>
    d3.range(SATELLITES_SCHEMA).map((k) => ({
      angle, plan, depart: (360 * k) / SATELLITES_SCHEMA + (360 * plan) / (SATELLITES_SCHEMA * nombre),
    })));
  svg.append("g").attr("class", "globe-satellites").selectAll("circle").data(satellites).join("circle")
    .attr("r", 7).attr("class", "satellite").attr("fill", (s) => couleurPlan(s.plan, nombre));
}

/** Place les satellites des deux globes à un instant donné (secondes). */
function placerSatellitesSchema(secondes) {
  d3.selectAll(".globe-satellites circle").each(function (s) {
    const p = projeterSchema(s.angle, s.depart + (360 * secondes) / TOUR_SCHEMA_S);
    this.setAttribute("cx", p.x * 100);
    this.setAttribute("cy", p.y * 100);
    this.setAttribute("opacity", p.cache ? 0 : 1);
  });
}

/**
 * Heures de passage au-dessus d'un même lieu : chaque orbite passe deux fois par jour, à douze
 * heures d'écart (une fois en montant vers le nord, une fois en descendant).
 * Deux orbites opposées (à un demi-tour l'une de l'autre) passent donc aux mêmes heures.
 * @returns {{heure: number, plan: number}[]} heures entre 0 et 24
 */
function heuresDePassage(nombre, etalement) {
  return anglesOrbites(nombre, etalement).flatMap((angle, plan) =>
    [0, 12].map((demiTour) => ({ heure: (angle / 15 + demiTour) % 24, plan })));
}

/**
 * Dessine le cadran de 24 h : un trait par passage, et un trou entre deux horaires en couleur.
 * @param {string} classe - couleur du trou : celle du verdict simulé (« conforme »…), ou « neutre »
 * @returns {{horaires: number, trou: number}} nombre d'horaires, et heures entre deux horaires
 */
function dessinerCadran(id, nombre, etalement, classe) {
  const svg = d3.select(id);
  svg.selectAll("*").remove();
  svg.attr("viewBox", "-90 -90 180 180");
  const passages = heuresDePassage(nombre, etalement);
  const heures = [...new Set(passages.map((p) => Math.round(p.heure * 1000) / 1000))].sort((a, b) => a - b);
  const trou = 24 / heures.length;                       // les horaires sont régulièrement espacés
  const angle = (heure) => (heure / 24) * 2 * Math.PI;   // 0 h en haut, sens des aiguilles

  svg.append("circle").attr("class", "cadran").attr("r", 62);
  svg.append("path").attr("class", `cadran-trou ${classe}`)
    .attr("d", d3.arc()({ innerRadius: 44, outerRadius: 62, startAngle: angle(heures[0]), endAngle: angle(heures[0] + trou) }));
  // Traits de passage : deux orbites aux mêmes heures se partagent le même trait
  const groupes = d3.groups(passages, (p) => Math.round(p.heure * 1000) / 1000);
  for (const [heure, membres] of groupes) {
    membres.forEach((p, i) => {
      const decalage = (i - (membres.length - 1) / 2) * 0.09;
      const [sx, sy] = [Math.sin(angle(heure) + decalage), -Math.cos(angle(heure) + decalage)];
      svg.append("line").attr("class", "cadran-passage").attr("stroke", couleurPlan(p.plan, nombre))
        .attr("x1", sx * 42).attr("y1", sy * 42).attr("x2", sx * 66).attr("y2", sy * 66);
    });
  }
  for (const heure of [0, 6, 12, 18]) {
    svg.append("text").attr("class", "jauge-texte").attr("text-anchor", "middle").attr("dominant-baseline", "middle")
      .attr("x", Math.sin(angle(heure)) * 79).attr("y", -Math.cos(angle(heure)) * 79).text(`${heure} h`);
  }
  svg.append("text").attr("class", "cadran-nombre").attr("text-anchor", "middle").attr("y", 2).text(heures.length);
  svg.append("text").attr("class", "jauge-texte").attr("text-anchor", "middle").attr("y", 18).text("horaires");
  return { horaires: heures.length, trou };
}

/** Résultat simulé (plus long trou, en h, et verdict) d'une constellation de référence, ou null en mode direct. */
function trouSimule(nombre, etalement) {
  const c = etat.synthese?.constellations.find((x) => x.nombre_plans === nombre && x.etalement_raan_deg === etalement
    && x.satellites_par_plan === REFERENCE_SCHEMA.satellites_par_plan && x.altitude_km === REFERENCE_SCHEMA.altitude_km);
  const rang = etat.config.exigences.findIndex((e) => e.metrique === "trou_max_p95_h");
  return c ? { trou_h: c.resultats.fixes.estimations[rang], statut: STATUTS[c.resultats.fixes.statuts[rang]] } : null;
}

/** Redessine les deux schémas pour le nombre d'orbites choisi, et la phrase qui les compare. */
function dessinerSchemas() {
  const nombre = Number($("orbites-schema").value);
  $("val-orbites-schema").textContent = nombre;
  const bilans = {};
  for (const [nom, etalement] of [["etoile", 180], ["delta", 360]]) {
    const simule = trouSimule(nombre, etalement);
    dessinerGlobe(`#globe-${nom}`, nombre, etalement);
    bilans[nom] = dessinerCadran(`#cadran-${nom}`, nombre, etalement, simule ? simule.statut.classe : "neutre");
    $(`bilan-${nom}`).innerHTML = simule
      ? `Plus long trou simulé : <strong class="${simule.statut.classe}">${simule.statut.symbole} ${dureeLisible(simule.trou_h * 60)}</strong> (limite ${dureeLisible(limiteTrou())})`
      : `Un passage toutes les ${dureeLisible(bilans[nom].trou * 60)} environ.`;
  }
  const pair = nombre % 2 === 0;
  // En delta, l'orbite n° k se superpose à celle qui est un demi-tour plus loin : « 1 et 3, 2 et 4 »
  const paires = d3.range(1, nombre / 2 + 1).map((k) => `${k} et ${k + nombre / 2}`).join(", ");
  $("conclusion-schemas").textContent = pair
    ? `Avec ${nombre} orbites, l'étoile passe à ${bilans.etoile.horaires} horaires différents et le delta à ${bilans.delta.horaires} seulement : ` +
      `ses orbites se superposent deux à deux (${paires}) et passent aux mêmes heures. La moitié ne sert donc pas à combler les trous.`
    : `Avec ${nombre} orbites, un nombre impair, aucune orbite du delta ne retombe sur une autre : les deux répartitions passent à ${bilans.etoile.horaires} horaires et se valent. Essayez ${nombre === 5 ? 4 : nombre + 1} orbites.`;
  placerSatellitesSchema(0);
}

/** Fait tourner les satellites des schémas tant que l'onglet est affiché. */
function animerSchemas(horodatage) {
  if ($("vue-comprendre").hidden) return;
  placerSatellitesSchema(horodatage / 1000);
  requestAnimationFrame(animerSchemas);
}

/** À l'affichage de l'onglet : dessine les schémas, et les anime sauf si le visiteur préfère sans mouvement. */
function afficherComprendre() {
  dessinerSchemas();
  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) requestAnimationFrame(animerSchemas);
}

/** Prépare l'onglet : vocabulaire et commandes, une fois au démarrage. */
function preparerComprendre() {
  $("vocabulaire").innerHTML = Object.values(LEXIQUE)
    .sort((a, b) => a.titre.localeCompare(b.titre, "fr"))
    .map((t) => `<div><dt>${t.titre}</dt><dd>${t.texte}</dd></div>`).join("");
  $("orbites-schema").addEventListener("input", dessinerSchemas);
  // « Essayer dans le simulateur » : même nombre d'orbites, répartition choisie
  document.querySelectorAll("[data-essayer]").forEach((bouton) => bouton.addEventListener("click", () => {
    const nombre = Number($("orbites-schema").value);
    afficherConstellation({
      nombre_satellites: nombre * REFERENCE_SCHEMA.satellites_par_plan, nombre_plans: nombre, phasage: 1,
      etalement_raan_deg: Number(bouton.dataset.essayer), altitude_km: REFERENCE_SCHEMA.altitude_km,
    });
  }));
}

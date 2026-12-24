/* ===========================================================================
   Interface du simulateur de performance mission (version 0.2).

   Règle de conception n° 1 : cette page ne refait aucun calcul de physique ni de
   statistique. Positions des satellites, accès des navires, rayon d'empreinte,
   verdicts, intervalles et courbes de convergence viennent tous du paquet Python.
   La page se contente de les dessiner et d'en tirer des grandeurs d'affichage
   (par exemple « depuis combien de temps ce navire n'a-t-il pas été vu ? »).

   Deux modes, choisis automatiquement au démarrage :
   - direct  : l'API répond (serveur) → curseurs libres, calcul à la demande ;
   - vitrine : pas d'API (GitHub Pages) → liste d'architectures précalculées,
               lues dans le dossier donnees/.

   Plan du fichier :
     1. Constantes et état de la page
     2. Utilitaires (formatage, téléchargement)
     3. Source des données (direct ou vitrine)
     4. Formulaire des paramètres
     5. Lancement d'une simulation
     6. Carte animée
     7. Lecture de l'animation (temps, horloge)
     8. Chronogramme 24 h
     9. Verdicts (jauges)
    10. Onglet Monte Carlo
    11. Onglet Comparaison
    12. Onglet Hypothèses
    13. Onglets et démarrage
   =========================================================================== */

"use strict";

/* ---------------------------------------------------------------------------
   1. Constantes et état de la page
   --------------------------------------------------------------------------- */

// Délai maximal de réponse de /api/sante avant de basculer en mode vitrine (ms)
const DELAI_DETECTION_API_MS = 2500;

// Fond de carte : terres émergées au 1/110 000 000 (léger, suffisant à cette échelle)
const URL_FOND_DE_CARTE = "https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/land-110m.json";

// Durée de la traînée derrière chaque satellite (min) : environ une révolution à 520 km
const TRAINEE_MIN = 95;

// Âge de l'information sur un navire (min) : seuils de la spécification
const AGE_RECENT_MIN = 120;   // moins de 2 h : vert clair
const AGE_ANCIEN_MIN = 180;   // plus de 3 h : gris (entre les deux : transition progressive)

// Rayon des symboles à l'écran (pixels), indépendant du zoom
const RAYON_NAVIRE_PX = 4;
const RAYON_SATELLITE_PX = 5;

// Agrandissement autour de la zone pour le bouton « Zone » : on voit arriver les passages
const MARGE_ZOOM_ZONE = 3.2;

// Architecture affichée au démarrage (point de départ du critère IHM-02)
const ARCHITECTURE_INITIALE = "walker_12_4_1_520km";

// Libellés et classes CSS des trois états de verdict (mêmes valeurs que verification.py)
const STATUTS = {
  "CONFORME": { libelle: "Conforme", classe: "conforme" },
  "NON CONFORME": { libelle: "Non conforme", classe: "non-conforme" },
  "INDÉTERMINÉ": { libelle: "Indéterminé", classe: "indetermine" },
};

// État de la page : tout ce qui est partagé entre les blocs ci-dessous
const etat = {
  mode: null,                 // "direct" ou "vitrine"
  config: null,               // réponse de /api/configurations
  animation: null,            // réponse de /api/animation pour l'architecture affichée
  simulation: null,           // réponse de /api/simuler pour l'architecture affichée
  simulationPrecedente: null, // pour afficher l'écart entre deux simulations
  temps_min: 0,               // instant affiché, en minutes depuis le début de l'animation
  enLecture: false,           // l'animation tourne-t-elle ?
  generation: 0,              // numéro de la dernière demande (ignore les réponses périmées)
  carte: null,                // objets d3 de la carte (projection, calques, zoom)
  comparaison: new Map(),     // résultats de l'onglet Comparaison, par clé de paramètres
  redessinerAuRetour: false,  // taille d'écran changée pendant que la carte était cachée
};

/* ---------------------------------------------------------------------------
   2. Utilitaires
   --------------------------------------------------------------------------- */

/** Raccourci : élément de la page par son identifiant. */
const $ = (id) => document.getElementById(id);

/**
 * Formate un nombre à la française (virgule décimale, espace des milliers).
 * @param {number} valeur - nombre à formater
 * @param {number} decimales - nombre de décimales affichées
 */
function nombreFr(valeur, decimales = 2) {
  return valeur.toLocaleString("fr-FR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
}

/** Nombre de décimales d'une exigence : 3 pour une proportion, 2 pour une durée (comme le rapport). */
const decimalesDe = (exigence) => (exigence.unite === "" ? 3 : 2);

/** Valeur suivie de son unité, par exemple « 1,95 h » ou « 0,999 ». */
function valeurAvecUnite(valeur, exigence) {
  return nombreFr(valeur, decimalesDe(exigence)) + (exigence.unite ? ` ${exigence.unite}` : "");
}

/** Signe de comparaison lisible : « ≤ » ou « ≥ ». */
const signe = (sens) => (sens === "<=" ? "≤" : "≥");

/**
 * Durée en minutes écrite en heures et minutes, par exemple 196 → « 3 h 16 ».
 * @param {number} minutes - durée (min)
 */
function dureeHeuresMinutes(minutes) {
  const total = Math.round(minutes);
  const heures = Math.floor(total / 60);
  const reste = String(total % 60).padStart(2, "0");
  return `${heures} h ${reste}`;
}

/**
 * Télécharge un document JSON. En cas d'erreur HTTP, lève une erreur dont le message
 * reprend le détail renvoyé par l'API (déjà rédigé en français).
 * @param {string} url - adresse relative à la page
 * @param {object} options - options de fetch, plus delai_ms (abandon au-delà)
 */
async function lireJson(url, options = {}) {
  const controleur = new AbortController();
  const minuterie = options.delai_ms ? setTimeout(() => controleur.abort(), options.delai_ms) : null;
  try {
    const reponse = await fetch(url, { ...options, signal: controleur.signal });
    const corps = await reponse.json().catch(() => null);
    if (!reponse.ok) {
      const detail = corps && corps.detail;
      const message = Array.isArray(detail) ? detail.join(" ; ") : detail || `erreur ${reponse.status}`;
      throw new Error(message);
    }
    return corps;
  } finally {
    if (minuterie) clearTimeout(minuterie);
  }
}

/** Envoie des paramètres en POST et renvoie la réponse JSON. */
function envoyerJson(url, donnees) {
  return lireJson(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(donnees),
  });
}

/**
 * Couleur d'un plan orbital : teintes bleu-violet réparties entre 205° et 290°,
 * pour ne jamais se confondre avec le vert, le rouge et l'ambre des verdicts.
 * @param {number} plan - numéro du plan (0, 1, …)
 * @param {number} nombrePlans - nombre total de plans
 */
function couleurPlan(plan, nombrePlans) {
  const teinte = nombrePlans <= 1 ? 215 : 205 + (85 * plan) / (nombrePlans - 1);
  return d3.hsl(teinte, 0.6, 0.42).formatHex();
}

/**
 * Remet les polygones d'un GeoJSON dans le sens attendu par d3.
 *
 * Le GeoJSON standard (RFC 7946) parcourt le contour extérieur dans le sens inverse des
 * aiguilles d'une montre ; d3, qui travaille sur la sphère, attend l'inverse. Sinon, d3
 * comprend « toute la Terre sauf la zone ». Test : une zone qui couvre plus d'une
 * demi-sphère (aire > 2π stéradians) est forcément retournée. Pur affichage : le calcul
 * Python (shapely) n'est pas concerné.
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

/** Lit une couleur définie dans style.css (variable CSS), pour l'utiliser dans les dessins d3. */
const couleurCss = (nom) => getComputedStyle(document.documentElement).getPropertyValue(nom).trim();

/* ---------------------------------------------------------------------------
   3. Source des données : API en direct, ou fichiers précalculés (vitrine)
   --------------------------------------------------------------------------- */

const source = {
  /** Détecte le mode : direct si /api/sante répond, vitrine sinon. */
  async detecter() {
    try {
      const sante = await lireJson("api/sante", { delai_ms: DELAI_DETECTION_API_MS });
      return sante && sante.statut === "ok" ? "direct" : "vitrine";
    } catch {
      return "vitrine";
    }
  },

  /** Configuration de départ : scénario, architectures, exigences, hypothèses, bornes. */
  configurations() {
    return etat.mode === "direct" ? lireJson("api/configurations") : lireJson("donnees/configurations.json");
  },

  /**
   * Résultats Monte Carlo d'une architecture.
   * @param {object} parametres - paramètres de l'architecture et de l'étude (mode direct)
   * @param {string} nom - nom de l'architecture précalculée (mode vitrine)
   */
  simuler(parametres, nom) {
    return etat.mode === "direct"
      ? envoyerJson("api/simuler", parametres)
      : lireJson(`donnees/architectures/${nom}/simuler.json`);
  },

  /** Données de l'animation sur 24 h d'une architecture (mêmes arguments que simuler). */
  animer(parametres, nom) {
    return etat.mode === "direct"
      ? envoyerJson("api/animation", parametres)
      : lireJson(`donnees/architectures/${nom}/animation.json`);
  },
};

/* ---------------------------------------------------------------------------
   4. Formulaire des paramètres
   --------------------------------------------------------------------------- */

// Curseurs simples : identifiant du champ → format d'affichage de la valeur
const FORMATS_CURSEURS = {
  "plans": (v) => `${v}`,
  "par-plan": (v) => `${v}`,
  "phasage": (v) => `${v}`,
  "altitude": (v) => `${v} km`,
  "inclinaison": (v) => `${nombreFr(Number(v), 1)}°`,
  "masque": (v) => `${v}°`,
  "champ": (v) => `±${v}°`,
  "delai": (v) => `${nombreFr(Number(v), 1)} h`,
  "tirages": (v) => `${v}`,
};

/** Applique aux curseurs les bornes renvoyées par l'API (une seule source pour les limites). */
function appliquerBornes(bornes) {
  const regler = (id, [min, max]) => { $(id).min = min; $(id).max = max; };
  regler("plans", bornes.nombre_plans);
  regler("altitude", bornes.altitude_km);
  regler("inclinaison", bornes.inclinaison_deg);
  regler("masque", bornes.masque_elevation_deg);
  regler("champ", bornes.demi_angle_champ_deg);
  regler("delai", bornes.delai_acces_h);
  regler("tirages", bornes.n_tirages);
}

/**
 * Met à jour ce qui dépend d'autres curseurs : satellites par plan (au plus le maximum
 * de l'API divisé par le nombre de plans), phasage (0 ≤ f < p), tirages (budget de calcul),
 * puis les valeurs affichées à côté de chaque curseur.
 */
function mettreAJourFormulaire() {
  const bornes = etat.config.bornes;
  const plans = Number($("plans").value);

  // Satellites par plan : t = p × s doit rester dans les bornes de l'API
  $("par-plan").max = Math.max(1, Math.floor(bornes.nombre_satellites[1] / plans));
  if (Number($("par-plan").value) > Number($("par-plan").max)) $("par-plan").value = $("par-plan").max;
  const total = plans * Number($("par-plan").value);
  $("total-satellites").textContent = `${total} satellite${total > 1 ? "s" : ""} au total`;

  // Phasage de Walker : 0 ≤ f < p
  $("phasage").max = Math.max(0, plans - 1);
  $("phasage").disabled = plans === 1;
  if (Number($("phasage").value) > plans - 1) $("phasage").value = plans - 1;

  // Tirages : le serveur refuse au-delà du budget satellites × tirages
  const maxTirages = Math.min(bornes.n_tirages[1], Math.floor(bornes.budget_satellites_tirages / total));
  $("tirages").max = maxTirages;
  if (Number($("tirages").value) > maxTirages) $("tirages").value = maxTirages;
  $("aide-tirages").textContent = `${maxTirages} au plus avec ${total} satellites.`;

  // Inclinaison et champ : curseurs actifs ou non selon les cases à cocher
  $("bloc-inclinaison").hidden = $("heliosynchrone").checked;
  $("champ").disabled = $("champ-illimite").checked;

  // Valeur affichée à côté de chaque curseur
  for (const [id, format] of Object.entries(FORMATS_CURSEURS)) {
    $(`val-${id}`).textContent = format($(id).value);
  }
  $("val-champ").textContent = $("champ-illimite").checked ? "non limitant" : FORMATS_CURSEURS.champ($("champ").value);
}

/** Paramètres de la simulation, au format attendu par l'API (voir api.py). */
function lireParametres() {
  const plans = Number($("plans").value);
  return {
    nombre_satellites: plans * Number($("par-plan").value),
    nombre_plans: plans,
    phasage: Number($("phasage").value),
    etalement_raan_deg: Number(document.querySelector('input[name="motif"]:checked').value),
    altitude_km: Number($("altitude").value),
    inclinaison: $("heliosynchrone").checked ? "heliosynchrone" : Number($("inclinaison").value),
    masque_elevation_deg: Number($("masque").value),
    demi_angle_champ_deg: $("champ-illimite").checked ? null : Number($("champ").value),
    delai_acces_h: Number($("delai").value),
    n_tirages: Number($("tirages").value),
  };
}

/** Place les curseurs sur les valeurs d'une architecture d'exemple. */
function ecrireParametres(p) {
  document.querySelector(`input[name="motif"][value="${p.etalement_raan_deg}"]`).checked = true;
  $("plans").value = p.nombre_plans;
  $("par-plan").value = p.nombre_satellites / p.nombre_plans;
  $("phasage").value = p.phasage;
  $("altitude").value = p.altitude_km;
  $("heliosynchrone").checked = p.inclinaison === "heliosynchrone";
  if (p.inclinaison !== "heliosynchrone") $("inclinaison").value = p.inclinaison;
  $("masque").value = p.masque_elevation_deg;
  $("champ-illimite").checked = p.demi_angle_champ_deg === null;
  if (p.demi_angle_champ_deg !== null) $("champ").value = p.demi_angle_champ_deg;
  mettreAJourFormulaire();
}

/**
 * Nom de l'architecture d'exemple qui correspond exactement aux curseurs, ou "" s'il n'y en
 * a pas (« réglage personnalisé »). Seuls les paramètres d'architecture sont comparés.
 */
function exempleCorrespondant() {
  const p = lireParametres();
  const exemple = etat.config.architectures.find((a) =>
    Object.entries(a.parametres).every(([cle, valeur]) => p[cle] === valeur));
  return exemple ? exemple.nom : "";
}

/** Prépare le formulaire (mode direct) ou la liste des architectures (mode vitrine). */
function preparerFormulaire() {
  const config = etat.config;
  const options = config.architectures.map((a) => `<option value="${a.nom}">${a.resume}</option>`).join("");

  if (etat.mode === "vitrine") {
    $("formulaire").hidden = true;
    $("choix-vitrine").hidden = false;
    $("liste-architectures").innerHTML = options;
    $("liste-architectures").value = ARCHITECTURE_INITIALE;
    $("liste-architectures").addEventListener("change", () => lancer());
    return;
  }

  appliquerBornes(config.bornes);
  $("delai").value = config.scenario.delai_acces_h;
  $("tirages").value = config.bornes.tirages_par_defaut;
  $("exemple").innerHTML = `<option value="">Réglage personnalisé</option>${options}`;

  // Choisir un exemple place les curseurs et lance la simulation aussitôt (démonstration)
  $("exemple").addEventListener("change", () => {
    const exemple = config.architectures.find((a) => a.nom === $("exemple").value);
    if (exemple) { ecrireParametres(exemple.parametres); lancer(); }
  });
  // Toucher un curseur met à jour les valeurs affichées et le nom de l'exemple
  // (la liste des exemples envoie aussi « input » avant « change » : on l'ignore ici,
  // sinon elle serait remise sur l'ancienne architecture avant d'être appliquée)
  $("formulaire").addEventListener("input", (evenement) => {
    if (evenement.target.id === "exemple") return;
    mettreAJourFormulaire();
    $("exemple").value = exempleCorrespondant();
  });
  $("formulaire").addEventListener("submit", (evenement) => { evenement.preventDefault(); lancer(); });

  const initiale = config.architectures.find((a) => a.nom === ARCHITECTURE_INITIALE) || config.architectures[0];
  ecrireParametres(initiale.parametres);
  $("exemple").value = initiale.nom;
}

/* ---------------------------------------------------------------------------
   5. Lancement d'une simulation
   --------------------------------------------------------------------------- */

/**
 * Demande l'animation puis la simulation de l'architecture choisie, et met à jour la page.
 * L'animation arrive en une fraction de seconde : la carte change tout de suite ;
 * les verdicts suivent quand le Monte Carlo est terminé (quelques secondes).
 */
async function lancer() {
  const generation = ++etat.generation;   // toute réponse d'une demande antérieure sera ignorée
  const parametres = etat.mode === "direct" ? lireParametres() : null;
  const nom = etat.mode === "vitrine" ? $("liste-architectures").value : null;
  const message = $("etat-calcul");
  const bouton = $("lancer");

  bouton.disabled = true;
  message.classList.remove("erreur");
  document.querySelector(".verdicts").classList.add("en-calcul");

  // Compteur de secondes pendant le calcul, pour montrer que le serveur travaille
  const debut = performance.now();
  const tirages = parametres ? parametres.n_tirages : "";
  const afficherAttente = () => {
    const secondes = Math.round((performance.now() - debut) / 1000);
    message.textContent = etat.mode === "direct"
      ? `Simulation de ${tirages} tirages en cours… ${secondes} s`
      : "Chargement des résultats précalculés…";
  };
  afficherAttente();
  const minuterie = setInterval(afficherAttente, 1000);

  try {
    // 1) Animation : la carte et le chronogramme changent immédiatement
    const animation = await source.animer(parametres, nom);
    if (generation !== etat.generation) return;
    etat.animation = animation;
    dessinerAnimation();

    // 2) Monte Carlo : verdicts, convergence, valeurs par tirage
    const simulation = await source.simuler(parametres, nom);
    if (generation !== etat.generation) return;
    etat.simulationPrecedente = etat.simulation;
    etat.simulation = simulation;
    afficherVerdicts();
    afficherMonteCarlo();
    if (!$("vue-comparaison").hidden) afficherComparaison();

    message.textContent = etat.mode === "direct"
      ? `Calculé en ${nombreFr(simulation.duree_calcul_s, 1)} s. Empreinte de configuration : ${simulation.empreinte}.`
      : `Résultats précalculés, empreinte de configuration ${simulation.empreinte}.`;
  } catch (erreur) {
    if (generation !== etat.generation) return;
    message.textContent = `Calcul impossible : ${erreur.message}`;
    message.classList.add("erreur");
  } finally {
    clearInterval(minuterie);
    if (generation === etat.generation) {
      bouton.disabled = false;
      document.querySelector(".verdicts").classList.remove("en-calcul");
    }
  }
}

/* ---------------------------------------------------------------------------
   6. Carte animée
   --------------------------------------------------------------------------- */

/**
 * Crée la carte : projection équirectangulaire du monde entier, fond (terres,
 * méridiens et parallèles tous les 10°), zone surveillée, puis les calques vides
 * des traces, empreintes, navires et satellites. Le zoom agit sur le groupe « monde ».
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
  const monde = svg.append("g");

  monde.append("path").attr("class", "graticule").attr("d", chemin(d3.geoGraticule().step([10, 10])()));
  if (terres) monde.append("path").attr("class", "terre").attr("d", chemin(terres));
  const zone = etat.config.scenario.zone;
  monde.append("path").attr("class", "zone").attr("d", chemin(zone));

  // Calques dans l'ordre de superposition : traces, empreintes, navires, satellites
  const calques = {
    traces: monde.append("g"),
    empreintes: monde.append("g"),
    navires: monde.append("g"),
    satellites: monde.append("g"),
  };

  // Zoom et déplacement (molette, pincement, glisser). Les symboles gardent leur taille à l'écran.
  const hautMonde = hauteur / 2 - largeur / 4;
  const zoom = d3.zoom()
    .scaleExtent([1, 60])
    .translateExtent([[0, Math.min(0, hautMonde)], [largeur, Math.max(hauteur, hauteur - hautMonde)]])
    .on("zoom", (evenement) => {
      monde.attr("transform", evenement.transform);
      etat.carte.echelle = evenement.transform.k;
      ajusterTailleSymboles();
    });
  svg.call(zoom);

  etat.carte = { svg, monde, projection, chemin, calques, zoom, largeur, hauteur, terres, echelle: 1 };
  $("zoom-zone").onclick = () => zoomerSurZone(true);
  $("zoom-monde").onclick = () => svg.transition().duration(600).call(zoom.transform, d3.zoomIdentity);
  zoomerSurZone(false);
}

/** Cadre la carte sur la zone surveillée, élargie pour voir arriver les satellites. */
function zoomerSurZone(avecTransition) {
  const { svg, zoom, chemin, largeur, hauteur } = etat.carte;
  const [[x0, y0], [x1, y1]] = chemin.bounds(etat.config.scenario.zone);
  const k = Math.min(largeur / ((x1 - x0) * MARGE_ZOOM_ZONE), hauteur / ((y1 - y0) * MARGE_ZOOM_ZONE));
  const transformation = d3.zoomIdentity
    .translate(largeur / 2 - k * (x0 + x1) / 2, hauteur / 2 - k * (y0 + y1) / 2)
    .scale(k);
  (avecTransition ? svg.transition().duration(600) : svg).call(zoom.transform, transformation);
}

/** Rayon des cercles divisé par le zoom : navires et satellites gardent la même taille à l'écran. */
function ajusterTailleSymboles() {
  if (!etat.carte) return;
  const k = etat.carte.echelle;
  etat.carte.calques.navires.selectAll("circle").attr("r", RAYON_NAVIRE_PX / k);
  etat.carte.calques.satellites.selectAll("circle").attr("r", RAYON_SATELLITE_PX / k);
}

/** Nombre de plans orbitaux de l'animation (les plans sont numérotés à partir de 0). */
const nombrePlansAnimation = () => 1 + d3.max(etat.animation.satellites, (s) => s.plan);

/**
 * Prépare les symboles de la nouvelle architecture : une traînée, une empreinte et un point
 * par satellite ; un cercle par navire. Les positions sont ensuite mises à jour à chaque image.
 */
function dessinerAnimation() {
  const a = etat.animation;
  const { calques } = etat.carte;
  const nombrePlans = nombrePlansAnimation();
  const couleur = (s) => couleurPlan(s.plan, nombrePlans);

  calques.traces.selectAll("path").data(a.satellites).join("path").attr("class", "trace").attr("stroke", couleur);
  calques.empreintes.selectAll("path").data(a.satellites).join("path")
    .attr("class", "empreinte").attr("stroke", couleur).attr("fill", couleur);
  calques.satellites.selectAll("circle").data(a.satellites).join("circle")
    .attr("class", "satellite").attr("fill", couleur);
  calques.navires.selectAll("circle").data(a.navires).join("circle")
    .attr("class", "navire")
    .attr("cx", (n) => etat.carte.projection([n.lon, n.lat])[0])
    .attr("cy", (n) => etat.carte.projection([n.lon, n.lat])[1]);

  ajusterTailleSymboles();
  afficherLegendeCarte();
  dessinerChronogramme();
  afficherInstant();
}

/**
 * Position d'un satellite à un instant quelconque, par interpolation linéaire entre deux
 * positions calculées par le paquet (pas de 60 s). Le passage de l'antiméridien (±180°)
 * est traité pour ne pas faire faire le tour du monde au satellite.
 * @param {object} s - satellite de l'animation (tableaux lat, lon)
 * @param {number} indice - indice fractionnaire dans ces tableaux
 * @returns {number[]} [longitude, latitude] en degrés
 */
function positionInterpolee(s, indice) {
  const i0 = Math.min(Math.floor(indice), s.lat.length - 1);
  const i1 = Math.min(i0 + 1, s.lat.length - 1);
  const fraction = indice - i0;
  let ecartLon = s.lon[i1] - s.lon[i0];
  if (ecartLon > 180) ecartLon -= 360;
  if (ecartLon < -180) ecartLon += 360;
  let lon = s.lon[i0] + fraction * ecartLon;
  if (lon > 180) lon -= 360;
  if (lon < -180) lon += 360;
  return [lon, s.lat[i0] + fraction * (s.lat[i1] - s.lat[i0])];
}

/**
 * Âge de l'information sur un navire à l'instant t : 0 s'il est vu en ce moment,
 * sinon le temps écoulé depuis la fin de son dernier accès, ou null s'il n'a pas encore été vu.
 * @param {object} navire - navire de l'animation (liste acces_min)
 * @param {number} t - instant (min)
 */
function ageInformation(navire, t) {
  let age = null;
  for (const [debut, fin] of navire.acces_min) {
    if (debut > t) break;          // accès futurs : ignorés (la liste est triée)
    age = t < fin ? 0 : t - fin;
  }
  return age;
}

/**
 * Couleur d'un navire selon l'âge de l'information : vert vif s'il est vu à l'instant,
 * vert clair s'il a été vu il y a moins de 2 h, gris au-delà de 3 h (transition entre les deux).
 */
function couleurNavire(age) {
  if (age === 0) return couleurCss("--vu");
  const echelle = d3.scaleLinear()
    .domain([0, AGE_RECENT_MIN, AGE_ANCIEN_MIN])
    .range([couleurCss("--vu-recent"), couleurCss("--vu-recent"), couleurCss("--ancien")])
    .clamp(true);
  return echelle(age);
}

/** Redessine la carte et le chronogramme à l'instant etat.temps_min. */
function afficherInstant() {
  const a = etat.animation;
  if (!a || !etat.carte) return;
  const t = etat.temps_min;
  const { calques, chemin, projection } = etat.carte;
  const pasMin = a.pas_affichage_s / 60;
  const indice = t / pasMin;
  const longueurTrainee = Math.round(TRAINEE_MIN / pasMin);

  // Satellites : position courante, traînée sur la dernière révolution, empreinte au sol
  const positions = a.satellites.map((s) => positionInterpolee(s, indice));
  calques.satellites.selectAll("circle")
    .attr("cx", (_, i) => projection(positions[i])[0])
    .attr("cy", (_, i) => projection(positions[i])[1]);
  calques.traces.selectAll("path").attr("d", (s, i) => {
    const debut = Math.max(0, Math.floor(indice) - longueurTrainee);
    const points = [];
    for (let k = debut; k <= Math.floor(indice); k++) points.push([s.lon[k], s.lat[k]]);
    points.push(positions[i]);
    return chemin({ type: "LineString", coordinates: points });
  });
  const cercle = d3.geoCircle().radius(a.rayon_empreinte_deg);
  calques.empreintes.selectAll("path").attr("d", (_, i) => chemin(cercle.center(positions[i])()));

  // Navires : couleur selon l'âge de l'information
  let vus = 0;
  calques.navires.selectAll("circle").each(function (navire) {
    const age = ageInformation(navire, t);
    if (age === 0) vus += 1;
    d3.select(this).classed("jamais-vu", age === null).attr("fill", age === null ? null : couleurNavire(age));
  });

  // Curseur du chronogramme, curseur de temps et horloge : tous synchronisés sur t
  d3.select("#svg-chrono .chrono-curseur").attr("x1", etat.chrono.x(t)).attr("x2", etat.chrono.x(t));
  $("curseur-temps").value = Math.round(t);
  const date = new Date(new Date(a.date_debut).getTime() + t * 60000);
  const dateTexte = date.toLocaleString("fr-FR", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC",
  });
  $("horloge").textContent = `${dateTexte} UTC (début + ${dureeHeuresMinutes(t)}). Navires vus à cet instant : ${vus} sur ${a.navires.length}.`;
}

/** Légende de la carte : couleurs des plans, zone, empreinte et âge des navires. */
function afficherLegendeCarte() {
  const a = etat.animation;
  const nombrePlans = nombrePlansAnimation();
  const plans = d3.range(nombrePlans).map((p) =>
    `<span><i class="pastille trait" style="border-color:${couleurPlan(p, nombrePlans)}"></i>Plan ${p + 1}</span>`).join("");
  const limite = a.rayon_champ_deg !== null && a.rayon_champ_deg <= a.rayon_masque_deg ? "le champ de l'antenne" : "le masque d'élévation";
  $("legende-carte").innerHTML = `${plans}
    <span><i class="pastille pointilles"></i>Zone surveillée</span>
    <span><i class="pastille" style="background:var(--vu)"></i>Navire vu à l'instant</span>
    <span><i class="pastille" style="background:var(--vu-recent)"></i>Vu il y a moins de 2 h</span>
    <span><i class="pastille" style="background:var(--ancien)"></i>Plus de 3 h</span>
    <span><i class="pastille" style="background:var(--surface);border-color:var(--ancien)"></i>Pas encore vu</span>
    <span>Empreinte au sol : rayon ${nombreFr(a.rayon_empreinte_deg, 1)}°, limité par ${limite}</span>`;
}

/* ---------------------------------------------------------------------------
   7. Lecture de l'animation
   --------------------------------------------------------------------------- */

let derniereImage = null;   // horodatage de l'image précédente (ms), pour mesurer le temps écoulé

/**
 * Une image de l'animation : avance l'instant affiché selon la vitesse choisie
 * (minutes simulées par seconde réelle), puis redessine. Revient au début après 24 h.
 */
function image(horodatage) {
  if (!etat.enLecture) { derniereImage = null; return; }
  if (derniereImage !== null && etat.animation) {
    const secondes = (horodatage - derniereImage) / 1000;
    const duree = etat.animation.duree_h * 60;
    etat.temps_min = (etat.temps_min + secondes * Number($("vitesse").value)) % duree;
    afficherInstant();
  }
  derniereImage = horodatage;
  requestAnimationFrame(image);
}

/** Démarre ou arrête l'animation. */
function basculerLecture(enLecture) {
  etat.enLecture = enLecture;
  $("lecture").textContent = enLecture ? "Pause" : "Lecture";
  $("lecture").setAttribute("aria-pressed", String(enLecture));
  if (enLecture) requestAnimationFrame(image);
}

/** Place l'animation à un instant donné (curseur de temps, clic sur le chronogramme). */
function allerA(t) {
  if (!etat.animation) return;
  etat.temps_min = Math.max(0, Math.min(t, etat.animation.duree_h * 60));
  afficherInstant();
}

/* ---------------------------------------------------------------------------
   8. Chronogramme 24 h
   --------------------------------------------------------------------------- */

etat.chrono = { x: () => 0 };   // échelle des temps, recréée à chaque dessin

/**
 * Dessine la barre « zone vue » (au moins un navire observé), met en évidence le plus
 * long trou par des hachures et place le repère de l'instant courant.
 */
function dessinerChronogramme() {
  const a = etat.animation;
  const svg = d3.select("#svg-chrono");
  svg.selectAll("*").remove();
  const largeur = svg.node().getBoundingClientRect().width;
  if (largeur === 0) return;                 // chronogramme caché : redessiné à son retour
  const marge = { gauche: 8, droite: 16 };   // à droite : place pour l'étiquette « 24 h »
  const ligne = { y: 6, hauteur: 34 };
  const duree = a.duree_h * 60;
  const x = d3.scaleLinear().domain([0, duree]).range([marge.gauche, largeur - marge.droite]);
  etat.chrono.x = x;
  svg.attr("viewBox", `0 0 ${largeur} 76`);

  // Motif de hachures pour le trou maximal
  svg.append("defs").append("pattern")
    .attr("id", "hachures").attr("width", 6).attr("height", 6)
    .attr("patternUnits", "userSpaceOnUse").attr("patternTransform", "rotate(45)")
    .append("rect").attr("width", 2).attr("height", 6).attr("fill", couleurCss("--encre"));

  svg.append("rect").attr("class", "chrono-fond")
    .attr("x", x(0)).attr("y", ligne.y).attr("width", x(duree) - x(0)).attr("height", ligne.hauteur);
  svg.append("g").selectAll("rect").data(a.zone_vue.acces_min).join("rect")
    .attr("class", "chrono-vu")
    .attr("x", ([debut]) => x(debut))
    .attr("width", ([debut, fin]) => Math.max(1, x(Math.min(fin, duree)) - x(debut)))
    .attr("y", ligne.y).attr("height", ligne.hauteur);
  const [debutTrou, finTrou] = a.zone_vue.trou_max_min;
  svg.append("rect").attr("class", "chrono-trou")
    .attr("x", x(debutTrou)).attr("width", Math.max(1, x(Math.min(finTrou, duree)) - x(debutTrou)))
    .attr("y", ligne.y + ligne.hauteur * 0.25).attr("height", ligne.hauteur * 0.5);

  // Axe des temps : une graduation toutes les 3 h
  svg.append("g").attr("class", "axe").attr("transform", `translate(0, ${ligne.y + ligne.hauteur})`)
    .call(d3.axisBottom(x).tickValues(d3.range(0, duree + 1, 180)).tickFormat((m) => `${m / 60} h`).tickSizeOuter(0));

  svg.append("line").attr("class", "chrono-curseur").attr("y1", 2).attr("y2", ligne.y + ligne.hauteur + 4);

  // Cliquer ou glisser sur le chronogramme déplace l'instant affiché
  const deplacer = (evenement) => allerA(x.invert(d3.pointer(evenement, svg.node())[0]));
  svg.on("pointerdown", (evenement) => { svg.node().setPointerCapture(evenement.pointerId); deplacer(evenement); })
    .on("pointermove", (evenement) => { if (evenement.buttons) deplacer(evenement); });

  $("legende-chrono").innerHTML = `
    <span><i class="pastille" style="background:var(--vu);border-radius:2px"></i>Au moins un navire observé</span>
    <span><i class="pastille hachures"></i>Plus long trou de la zone : ${dureeHeuresMinutes(finTrou - debutTrou)},
      de ${dureeHeuresMinutes(debutTrou)} à ${dureeHeuresMinutes(finTrou)}</span>`;
}

/* ---------------------------------------------------------------------------
   9. Verdicts
   --------------------------------------------------------------------------- */

/**
 * Dessine la jauge d'une exigence : l'intervalle de confiance (segment coloré selon
 * le verdict) et l'estimation (point), face au seuil (trait vertical). Le côté
 * acceptable du seuil est teinté : on lit la règle de décision d'un coup d'œil.
 * @param {SVGElement} element - élément svg de la jauge
 * @param {object} v - verdict renvoyé par l'API
 */
function dessinerJauge(element, v) {
  const svg = d3.select(element);
  svg.selectAll("*").remove();
  const largeur = element.getBoundingClientRect().width || 260;
  svg.attr("viewBox", `0 0 ${largeur} 40`);

  // Domaine affiché : intervalle et seuil, avec une marge de chaque côté
  const bas = Math.min(v.borne_inf, v.seuil);
  const haut = Math.max(v.borne_sup, v.seuil);
  const etendue = haut - bas || Math.abs(v.seuil) * 0.1 || 0.1;
  let domaine = [bas - etendue * 0.6, haut + etendue * 0.6];
  if (v.unite === "") domaine = [Math.max(0, domaine[0]), Math.min(1, domaine[1])];   // proportion
  const x = d3.scaleLinear().domain(domaine).range([6, largeur - 6]);
  const statut = STATUTS[v.statut] || STATUTS["INDÉTERMINÉ"];
  const couleur = couleurCss(`--${statut.classe}`);

  // Côté acceptable du seuil : à gauche pour « ≤ », à droite pour « ≥ »
  const [debut, fin] = v.sens === "<=" ? [x.range()[0], x(v.seuil)] : [x(v.seuil), x.range()[1]];
  svg.append("rect").attr("class", "jauge-acceptable").attr("x", debut).attr("width", Math.max(0, fin - debut))
    .attr("y", 8).attr("height", 16);
  svg.append("line").attr("class", "jauge-axe").attr("x1", x.range()[0]).attr("x2", x.range()[1]).attr("y1", 16).attr("y2", 16);
  svg.append("line").attr("class", "jauge-seuil").attr("x1", x(v.seuil)).attr("x2", x(v.seuil)).attr("y1", 4).attr("y2", 28);

  // Intervalle de confiance (au moins 3 px pour rester visible) et estimation
  const xInf = x(v.borne_inf);
  const xSup = Math.max(x(v.borne_sup), xInf + 3);
  svg.append("line").attr("x1", xInf).attr("x2", xSup).attr("y1", 16).attr("y2", 16)
    .attr("stroke", couleur).attr("stroke-width", 7).attr("stroke-linecap", "butt");
  svg.append("circle").attr("cx", x(v.estimation)).attr("cy", 16).attr("r", 3.5)
    .attr("fill", couleurCss("--surface")).attr("stroke", couleur).attr("stroke-width", 2);

  svg.append("text").attr("class", "jauge-texte").attr("x", x(v.seuil)).attr("y", 39)
    .attr("text-anchor", "middle").text(`seuil ${nombreFr(v.seuil, decimalesDe(v))}`);
}

/** Affiche une jauge par exigence, avec la valeur, la marge et l'écart avec la simulation précédente. */
function afficherVerdicts() {
  const s = etat.simulation;
  const precedents = new Map((etat.simulationPrecedente?.verdicts || []).map((v) => [v.id, v]));
  $("resume-simulation").textContent =
    `${s.architecture.resume}. ${s.scenario.n_tirages} tirages, délai utile ${nombreFr(s.scenario.delai_acces_h, 1)} h, graine ${s.scenario.graine}.`;

  const liste = $("liste-verdicts");
  liste.innerHTML = "";
  for (const v of s.verdicts) {
    const statut = STATUTS[v.statut] || STATUTS["INDÉTERMINÉ"];
    const confiance = nombreFr(v.confiance * 100, 0);
    // La marge se mesure depuis la borne défavorable : positive = marge, négative = manque
    const marge = v.marge >= 0 ? `marge ${valeurAvecUnite(v.marge, v)}` : `manque ${valeurAvecUnite(-v.marge, v)}`;

    // Écart avec la simulation précédente (si elle existe et porte sur la même exigence)
    let ecart = "";
    const avant = precedents.get(v.id);
    if (avant) {
      const difference = v.estimation - avant.estimation;
      // Écart nul à l'arrondi affiché : on l'écrit en toutes lettres plutôt que « +0,00 h »
      const nul = nombreFr(Math.abs(difference), decimalesDe(v)) === nombreFr(0, decimalesDe(v));
      const texte = nul
        ? "Identique à la simulation précédente"
        : `${difference >= 0 ? "+" : "−"}${valeurAvecUnite(Math.abs(difference), v)} par rapport à la simulation précédente`;
      const changement = avant.statut !== v.statut ? `, qui était ${STATUTS[avant.statut].libelle.toLowerCase()}` : "";
      ecart = `<p class="verdict-ecart">${texte}${changement}.</p>`;
    }

    const element = document.createElement("li");
    element.className = `verdict ${statut.classe}`;
    element.innerHTML = `
      <div class="verdict-titre"><span class="verdict-id">${v.id}</span><span class="verdict-statut">${statut.libelle}</span></div>
      <p class="verdict-libelle">${v.libelle}</p>
      <div class="verdict-valeur">${valeurAvecUnite(v.estimation, v)} <small>exigé ${signe(v.sens)} ${valeurAvecUnite(v.seuil, v)}</small></div>
      <svg class="jauge" role="img" aria-label="Intervalle de confiance de ${valeurAvecUnite(v.borne_inf, v)} à ${valeurAvecUnite(v.borne_sup, v)}, seuil ${valeurAvecUnite(v.seuil, v)}"></svg>
      <p class="verdict-details">Intervalle à ${confiance} % : [${nombreFr(v.borne_inf, decimalesDe(v))} ; ${nombreFr(v.borne_sup, decimalesDe(v))}], ${marge}.</p>
      ${ecart}`;
    liste.appendChild(element);
  }
  // Les jauges se dessinent une fois toute la liste en place : leur largeur dépend du
  // nombre de colonnes, qui n'est connu qu'avec toutes les exigences affichées
  liste.querySelectorAll(".jauge").forEach((jauge, i) => dessinerJauge(jauge, s.verdicts[i]));
}

/* ---------------------------------------------------------------------------
   10. Onglet Monte Carlo : convergence et histogramme
   --------------------------------------------------------------------------- */

/** Remplit la liste des exigences de l'onglet (une fois, au démarrage). */
function preparerMonteCarlo() {
  $("exigence-mc").innerHTML = etat.config.exigences.map((e) => `<option value="${e.id}">${e.id} : ${e.libelle}</option>`).join("");
  $("exigence-mc").addEventListener("change", afficherMonteCarlo);
}

/** Dessine la convergence et l'histogramme de l'exigence choisie (si l'onglet est visible). */
function afficherMonteCarlo() {
  const s = etat.simulation;
  if (!s || $("vue-monte-carlo").hidden) return;
  const v = s.verdicts.find((x) => x.id === $("exigence-mc").value) || s.verdicts[0];
  const courbe = s.convergence[v.id];
  $("aide-mc").textContent =
    `${s.architecture.resume}, ${s.scenario.n_tirages} tirages. Méthode : ${v.methode === "bootstrap" ? "bootstrap sur les tirages" : "Clopper-Pearson sur l'ensemble des navires"}, confiance ${nombreFr(v.confiance * 100, 0)} %.`;
  dessinerConvergence(courbe, v);
  dessinerHistogramme(s.tirages[v.metrique], v);
}

/** Courbe de convergence : estimation (trait), intervalle (bande) et seuil (pointillés). */
function dessinerConvergence(courbe, v) {
  const svg = d3.select("#svg-convergence");
  svg.selectAll("*").remove();
  const { width: largeur, height: hauteur } = svg.node().getBoundingClientRect();
  const m = { haut: 12, droite: 12, bas: 34, gauche: 52 };
  svg.attr("viewBox", `0 0 ${largeur} ${hauteur}`);

  const points = courbe.estimation.map((e, i) => ({ n: i + 1, e, inf: courbe.borne_inf[i], sup: courbe.borne_sup[i] }));
  const valeurs = points.flatMap((p) => [p.e, p.inf, p.sup]).filter((x) => x !== null).concat(v.seuil);
  const [bas, haut] = d3.extent(valeurs);
  const marge = (haut - bas) * 0.08 || Math.abs(v.seuil) * 0.05 || 0.05;
  const x = d3.scaleLinear().domain([1, Math.max(2, points.length)]).range([m.gauche, largeur - m.droite]);
  const y = d3.scaleLinear().domain([bas - marge, haut + marge]).nice().range([hauteur - m.bas, m.haut]);

  svg.append("path").attr("class", "bande").attr("d", d3.area()
    .defined((p) => p.inf !== null).x((p) => x(p.n)).y0((p) => y(p.inf)).y1((p) => y(p.sup))(points));
  svg.append("path").attr("class", "courbe").attr("d", d3.line().x((p) => x(p.n)).y((p) => y(p.e))(points));
  svg.append("line").attr("class", "seuil").attr("x1", x.range()[0]).attr("x2", x.range()[1]).attr("y1", y(v.seuil)).attr("y2", y(v.seuil));

  svg.append("g").attr("class", "axe").attr("transform", `translate(0, ${hauteur - m.bas})`)
    .call(d3.axisBottom(x).ticks(Math.min(10, points.length)).tickFormat(d3.format("d")));
  svg.append("g").attr("class", "axe").attr("transform", `translate(${m.gauche}, 0)`)
    .call(d3.axisLeft(y).ticks(6).tickFormat((d) => nombreFr(d, decimalesDe(v))));
  svg.append("text").attr("class", "jauge-texte").attr("x", largeur - m.droite).attr("y", hauteur - 4)
    .attr("text-anchor", "end").text("nombre de tirages");
}

/** Histogramme des valeurs par tirage, avec le seuil en pointillés. */
function dessinerHistogramme(valeurs, v) {
  const svg = d3.select("#svg-histogramme");
  svg.selectAll("*").remove();
  const { width: largeur, height: hauteur } = svg.node().getBoundingClientRect();
  const m = { haut: 12, droite: 12, bas: 34, gauche: 36 };
  svg.attr("viewBox", `0 0 ${largeur} ${hauteur}`);

  // Domaine : valeurs et seuil ; élargi si toutes les valeurs sont égales
  let [bas, haut] = d3.extent(valeurs.concat(v.seuil));
  if (haut - bas < 1e-9) { bas -= 0.5; haut += 0.5; }
  const x = d3.scaleLinear().domain([bas, haut]).nice().range([m.gauche, largeur - m.droite]);
  const classes = d3.bin().domain(x.domain()).thresholds(x.ticks(Math.min(24, Math.max(6, valeurs.length / 2))))(valeurs);
  const y = d3.scaleLinear().domain([0, d3.max(classes, (c) => c.length)]).nice().range([hauteur - m.bas, m.haut]);

  svg.append("g").selectAll("rect").data(classes).join("rect").attr("class", "barre")
    .attr("x", (c) => x(c.x0) + 1).attr("width", (c) => Math.max(1, x(c.x1) - x(c.x0) - 2))
    .attr("y", (c) => y(c.length)).attr("height", (c) => y(0) - y(c.length));
  svg.append("line").attr("class", "seuil").attr("x1", x(v.seuil)).attr("x2", x(v.seuil)).attr("y1", m.haut).attr("y2", hauteur - m.bas);
  svg.append("g").attr("class", "axe").attr("transform", `translate(0, ${hauteur - m.bas})`)
    .call(d3.axisBottom(x).ticks(5).tickFormat((d) => nombreFr(d, decimalesDe(v))));
  svg.append("g").attr("class", "axe").attr("transform", `translate(${m.gauche}, 0)`).call(d3.axisLeft(y).ticks(5).tickFormat(d3.format("d")));
}

/* ---------------------------------------------------------------------------
   11. Onglet Comparaison
   Les quatre architectures d'exemple face aux mêmes tirages (même graine), comme
   comparer.py. En mode direct, chaque ligne est calculée par l'API avec le nombre
   de tirages et le délai du formulaire ; les résultats sont gardés en mémoire.
   --------------------------------------------------------------------------- */

async function afficherComparaison() {
  const config = etat.config;
  const tableau = $("tableau-comparaison");
  const direct = etat.mode === "direct";
  const reglages = direct ? { n_tirages: Number($("tirages").value), delai_acces_h: Number($("delai").value) } : {};
  const courante = etat.simulation?.architecture.nom;

  tableau.innerHTML = `<thead><tr><th>Architecture</th>${config.exigences.map((e) =>
    `<th>${e.id} (${signe(e.sens)} ${valeurAvecUnite(e.seuil, e)})</th>`).join("")}</tr></thead><tbody></tbody>`;
  const corps = tableau.querySelector("tbody");

  for (const [indice, architecture] of config.architectures.entries()) {
    const ligne = corps.insertRow();
    ligne.classList.toggle("courante", architecture.nom === courante);
    ligne.insertCell().textContent = architecture.resume;
    const cellules = config.exigences.map(() => Object.assign(ligne.insertCell(), { className: "nombre", textContent: "…" }));

    // Les tirages du formulaire peuvent dépasser le budget pour une grosse constellation
    const parametres = direct ? { ...architecture.parametres, ...reglages } : null;
    if (direct) {
      const maximum = Math.floor(config.bornes.budget_satellites_tirages / architecture.parametres.nombre_satellites);
      parametres.n_tirages = Math.min(parametres.n_tirages, maximum);
    }
    const cle = JSON.stringify(parametres ?? architecture.nom);
    $("aide-comparaison").textContent = direct
      ? `Calcul de l'architecture ${indice + 1} sur ${config.architectures.length}…`
      : "Résultats précalculés.";

    try {
      if (!etat.comparaison.has(cle)) etat.comparaison.set(cle, await source.simuler(parametres, architecture.nom));
      const resultat = etat.comparaison.get(cle);
      resultat.verdicts.forEach((v, i) => {
        const statut = STATUTS[v.statut];
        cellules[i].innerHTML = `<span class="${statut.classe}">${statut.libelle}</span><br>${valeurAvecUnite(v.estimation, v)}`;
      });
    } catch (erreur) {
      cellules.forEach((c) => { c.textContent = "—"; });
      $("aide-comparaison").textContent = `Calcul impossible : ${erreur.message}`;
      return;
    }
  }

  const exemple = etat.comparaison.get(JSON.stringify(direct
    ? { ...config.architectures[0].parametres, ...reglages } : config.architectures[0].nom));
  $("aide-comparaison").textContent =
    `Mêmes tirages pour toutes les architectures (graine ${config.scenario.graine}), ` +
    `${exemple ? exemple.scenario.n_tirages : ""} tirages, délai utile ${nombreFr(exemple ? exemple.scenario.delai_acces_h : config.scenario.delai_acces_h, 1)} h. ` +
    "Les écarts viennent donc de l'architecture, pas du hasard. La ligne grisée est l'architecture affichée sur la carte.";
}

/* ---------------------------------------------------------------------------
   12. Onglet Hypothèses
   --------------------------------------------------------------------------- */

/** Tableau du registre ; les hypothèses « à confirmer » sont mises en évidence. */
function afficherHypotheses() {
  const lignes = etat.config.hypotheses.map((h) => `
    <tr class="${h.statut === "accepté" ? "" : "a-confirmer"}">
      <td>${h.id}</td><td>${h.enonce}</td><td>${h.source}</td><td>${h.statut}</td>
    </tr>`).join("");
  $("tableau-hypotheses").innerHTML =
    `<thead><tr><th>Identifiant</th><th>Énoncé</th><th>Source</th><th>Statut</th></tr></thead><tbody>${lignes}</tbody>`;
}

/* ---------------------------------------------------------------------------
   13. Onglets et démarrage
   --------------------------------------------------------------------------- */

/** Affiche l'onglet demandé ; flèches gauche et droite pour passer d'un onglet à l'autre. */
function preparerOnglets() {
  const onglets = [...document.querySelectorAll('[role="tab"]')];
  const choisir = (onglet) => {
    for (const o of onglets) {
      const actif = o === onglet;
      o.setAttribute("aria-selected", String(actif));
      o.tabIndex = actif ? 0 : -1;
      $(o.getAttribute("aria-controls")).hidden = !actif;
    }
    // Les graphiques ont besoin de la largeur réelle : ils se dessinent quand l'onglet est visible
    if (onglet.id === "onglet-monte-carlo") afficherMonteCarlo();
    if (onglet.id === "onglet-comparaison") afficherComparaison();
    if (onglet.id === "onglet-carte" && etat.redessinerAuRetour) surRedimensionnement();
  };
  onglets.forEach((onglet, i) => {
    onglet.addEventListener("click", () => choisir(onglet));
    onglet.addEventListener("keydown", (evenement) => {
      const pas = { ArrowRight: 1, ArrowLeft: -1 }[evenement.key];
      if (!pas) return;
      const suivant = onglets[(i + pas + onglets.length) % onglets.length];
      suivant.focus();
      choisir(suivant);
    });
  });
}

/**
 * Redessine ce qui dépend de la largeur de l'écran (rotation du téléphone, fenêtre redimensionnée).
 * Si la carte est cachée (autre onglet affiché), sa largeur vaut 0 : on attend son retour.
 */
function surRedimensionnement() {
  if (!etat.carte) return;
  if (document.getElementById("svg-carte").getBoundingClientRect().width === 0) {
    etat.redessinerAuRetour = true;
    return;
  }
  etat.redessinerAuRetour = false;
  creerCarte(etat.carte.terres);
  if (etat.animation) dessinerAnimation();
  if (etat.simulation) { afficherVerdicts(); afficherMonteCarlo(); }
}

/** Démarrage : mode, configuration, fond de carte, puis première simulation. */
async function demarrer() {
  try {
    etat.mode = await source.detecter();
    etat.config = await source.configurations();
  } catch (erreur) {
    $("sous-titre").textContent = `Impossible de charger le scénario : ${erreur.message}`;
    return;
  }
  // Repère pour style.css : la disposition sur téléphone dépend du mode
  document.body.classList.add(`mode-${etat.mode}`);

  const s = etat.config.scenario;
  s.zone = orienterPourD3(s.zone);   // une seule fois : toute la carte utilise la zone orientée
  $("sous-titre").textContent =
    `Scénario « ${s.description.split(".")[0]} ». Fenêtre de ${s.duree_h} h, ${s.nombre_navires[0]} à ${s.nombre_navires[1]} navires.` +
    (etat.mode === "vitrine" ? " Version de démonstration, résultats précalculés." : "");

  // Fond de carte : si le téléchargement échoue, la carte reste utilisable sans les terres
  const terres = await lireJson(URL_FOND_DE_CARTE)
    .then((topo) => topojson.feature(topo, topo.objects.land))
    .catch(() => null);

  preparerFormulaire();
  preparerMonteCarlo();
  preparerOnglets();
  afficherHypotheses();
  creerCarte(terres);

  $("lecture").addEventListener("click", () => basculerLecture(!etat.enLecture));
  $("curseur-temps").addEventListener("input", (evenement) => allerA(Number(evenement.target.value)));
  let minuterie = null;
  window.addEventListener("resize", () => { clearTimeout(minuterie); minuterie = setTimeout(surRedimensionnement, 200); });

  await lancer();
  // Lecture automatique, sauf si l'utilisateur a demandé à réduire les animations
  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) basculerLecture(true);
}

demarrer();

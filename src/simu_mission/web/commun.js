/* ===========================================================================
   Partie commune : constantes, état de la page, formatage et source des données.

   Règle de conception n° 1 : la page ne refait aucun calcul de physique ni de statistique.
   Trajectoires, accès des navires, routes, verdicts, intervalles et coûts viennent tous du
   paquet Python. La page les dessine, les compare aux limites et les met en phrases.

   Deux modes, choisis automatiquement au démarrage :
   - direct  : l'API répond (serveur) → réglages libres, calcul à la demande ;
   - vitrine : pas d'API (GitHub Pages) → les curseurs parcourent une grille de
               constellations calculées à l'avance, lues dans le dossier donnees/.

   Ordre de chargement des scripts (voir index.html) :
     textes.js     définitions et formulations
     commun.js     ce fichier
     reglages.js   panneau « Votre constellation » et lancement d'une simulation
     carte.js      carte animée, navire suivi, calendrier de la semaine
     resultats.js  objectifs, Monte Carlo, comparaison, hypothèses
     comprendre.js schémas étoile et delta, vocabulaire
     guide.js      bulles de définition et visite guidée
     app.js        onglets et démarrage
   =========================================================================== */

"use strict";

/* ---------------------------------------------------------------------------
   Constantes
   --------------------------------------------------------------------------- */

// Délai maximal de réponse de /api/sante avant de basculer en mode vitrine (ms)
const DELAI_DETECTION_API_MS = 2500;

// Fond de carte : terres émergées au 1/110 000 000 (léger, suffisant à cette échelle)
const URL_FOND_DE_CARTE = "externe/land-110m.json";

// Constellation affichée au démarrage : trois objectifs sur quatre y sont manqués, et passer
// de « delta » à « étoile » suffit à tout mettre au vert. C'est la première découverte à faire.
const ARCHITECTURE_INITIALE = "walker_12_4_1_520km";

// Libellés, classes CSS et symboles des trois états de verdict (mêmes valeurs que verification.py).
// Le symbole double la couleur : le verdict reste lisible sans distinguer le vert du rouge.
const STATUTS = {
  "CONFORME": { libelle: "Atteint", classe: "conforme", symbole: "✓" },
  "NON CONFORME": { libelle: "Manqué", classe: "non-conforme", symbole: "✗" },
  "INDÉTERMINÉ": { libelle: "Trop juste", classe: "indetermine", symbole: "?" },
};

// État de la page : tout ce qui est partagé entre les fichiers
const etat = {
  mode: null,                 // "direct" ou "vitrine"
  config: null,               // scénario, architectures, exigences, hypothèses, bornes (et grille en vitrine)
  synthese: null,             // coût et verdicts de toute la grille (vitrine seulement)
  parametres: null,           // réglages de la constellation affichée
  animation: null,            // semaine animée de la constellation affichée
  simulation: null,           // résultats Monte Carlo de la constellation affichée
  simulationPrecedente: null, // pour dire si le dernier changement a amélioré les choses
  essais: new Map(),          // simulations déjà faites, par réglages (voir cleEssai)
  temps_min: 360,             // instant affiché (min) : on commence à 6 h, quand la carte a déjà des couleurs
  enLecture: false,           // l'animation tourne-t-elle ?
  navire: null,               // numéro du navire sélectionné, ou null
  suivi: false,               // la carte reste-t-elle centrée sur ce navire ?
  generation: 0,              // numéro de la dernière demande (ignore les réponses périmées)
  carte: null,                // objets d3 de la carte (projection, calques, zoom)
  redessinerAuRetour: false,  // taille d'écran changée pendant que la carte était cachée
};

/* ---------------------------------------------------------------------------
   Formatage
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

/** Accorde un nom avec un nombre : pluriel(3, "navire") → « 3 navires ». */
const pluriel = (nombre, nom) => `${nombre} ${nom}${nombre > 1 ? "s" : ""}`;

// Espace insécable : un nombre et son unité restent sur la même ligne
const INSECABLE = "\u00a0";

/** Durée en minutes écrite comme on la dit : 196 → « 3 h 16 », 180 → « 3 h », 45 → « 45 min ». */
function dureeLisible(minutes) {
  const total = Math.round(minutes);
  const morceaux = total < 60 ? [total, "min"]
    : total % 60 === 0 ? [total / 60, "h"]
      : [Math.floor(total / 60), "h", String(total % 60).padStart(2, "0")];
  return morceaux.join(INSECABLE);
}

/** Proportion écrite en pourcentage : 0,9989 → « 99,9 % ». */
const pourcentage = (proportion) =>
  `${(proportion * 100).toLocaleString("fr-FR", { maximumFractionDigits: 1 })}${INSECABLE}%`;

/** Valeur d'un objectif en langage courant : durée en heures et minutes, ou pourcentage. */
const valeurLisible = (valeur, exigence) => (exigence.unite === "h" ? dureeLisible(valeur * 60) : pourcentage(valeur));

/** Limite d'un objectif : « 3 h 00 au plus » ou « 95 % au moins ». */
const limiteLisible = (exigence) =>
  `${valeurLisible(exigence.seuil, exigence)} ${exigence.sens === "<=" ? "au plus" : "au moins"}`;

/** Une valeur est-elle du bon côté de la limite ? */
const respecteLimite = (valeur, exigence) =>
  (exigence.sens === "<=" ? valeur <= exigence.seuil : valeur >= exigence.seuil);

/**
 * Écart entre une valeur et la limite, en langage courant.
 * @returns {string} par exemple « 47 min de marge », « 1 h 39 de trop », « il manque 36,4 points »
 */
function ecartLisible(valeur, exigence) {
  const bon = respecteLimite(valeur, exigence);
  const ecart = Math.abs(valeur - exigence.seuil);
  if (exigence.unite === "h") {
    const minutes = ecart * 60;
    const duree = minutes < 1 ? "moins d'une minute" : dureeLisible(minutes);
    return bon ? `${duree} de marge` : `${duree} de trop`;
  }
  const points = `${(ecart * 100).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} points`;
  return bon ? `${points} de marge` : `il manque ${points}`;
}

/** Description d'une constellation en une phrase, sans notation technique. */
function descriptionConstellation(p) {
  const motif = p.nombre_plans === 1 ? "" : p.etalement_raan_deg === 180 ? " en étoile" : " en delta";
  return `${pluriel(p.nombre_satellites, "satellite")} sur ${pluriel(p.nombre_plans, "orbite")}${motif}, à ${nombreFr(p.altitude_km, 0)} km`;
}

/** Coût en millions d'euros fictifs, sans décimale. */
const coutLisible = (meur) => `${nombreFr(meur, 0)}${INSECABLE}M€`;

/* ---------------------------------------------------------------------------
   Couleurs
   --------------------------------------------------------------------------- */

/** Lit une couleur définie dans style.css (variable CSS), pour l'utiliser dans les dessins d3. */
const couleurCss = (nom) => getComputedStyle(document.documentElement).getPropertyValue(nom).trim();

/**
 * Couleur d'une orbite : teintes bleu-violet réparties entre 205° et 290°,
 * pour ne jamais se confondre avec le vert, le rouge et l'ambre des verdicts.
 * @param {number} plan - numéro de l'orbite (0, 1, …)
 * @param {number} nombrePlans - nombre total d'orbites
 */
function couleurPlan(plan, nombrePlans) {
  const teinte = nombrePlans <= 1 ? 215 : 205 + (85 * plan) / (nombrePlans - 1);
  return d3.hsl(teinte, 0.6, 0.42).formatHex();
}

/* ---------------------------------------------------------------------------
   Source des données : API en direct, ou fichiers précalculés (vitrine)
   --------------------------------------------------------------------------- */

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

/** Nom d'une constellation, construit comme dans api.py (ex. « etoile_12_4_1_520km »). */
function nomConstellation(p) {
  const exemple = etat.config.architectures.find((a) => memeArchitecture(a.parametres, p));
  if (exemple) return exemple.nom;
  const motif = p.etalement_raan_deg === 180 ? "etoile" : "walker";
  return `${motif}_${p.nombre_satellites}_${p.nombre_plans}_${p.phasage}_${p.altitude_km}km`;
}

/** Les deux jeux de paramètres décrivent-ils la même constellation ? (a : paramètres d'architecture seuls) */
const memeArchitecture = (a, b) => Object.entries(a).every(([cle, valeur]) => b[cle] === valeur);

/** Clé d'une simulation : les mêmes réglages donnent la même clé, quel que soit leur ordre. */
const cleEssai = (p) => JSON.stringify(Object.keys(p).sort().map((cle) => [cle, p[cle]]));

/** Nom de la variante précalculée qui correspond aux options (voir exporter_vitrine.py). */
const nomVariante = (p) => (p.navires_mobiles ? "mobiles" : "fixes") + (p.imprevus ? "_imprevus" : "");

const source = {
  traces: new Map(),   // trajectoires de référence déjà téléchargées, par altitude (vitrine)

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

  /** Synthèse de la grille (vitrine seulement) ; null si elle n'est pas disponible. */
  synthese() {
    return etat.mode === "direct" ? Promise.resolve(null) : lireJson("donnees/synthese.json").catch(() => null);
  },

  /** Trajectoire de référence d'une altitude, téléchargée une seule fois (vitrine). */
  trace(altitude_km) {
    if (!this.traces.has(altitude_km)) {
      const demande = lireJson(`donnees/traces/${altitude_km}.json`);
      demande.catch(() => this.traces.delete(altitude_km));   // en cas d'échec, on pourra réessayer
      this.traces.set(altitude_km, demande);
    }
    return this.traces.get(altitude_km);
  },

  /**
   * Charge ou calcule une constellation. En mode direct, l'animation arrive en premier (une
   * fraction de seconde) : elle est transmise aussitôt, sans attendre le Monte Carlo.
   * @param {object} parametres - réglages de la constellation et de l'étude
   * @param {function} surAnimation - appelée avec les données d'animation dès qu'elles sont là
   * @returns {Promise<object>} résultats Monte Carlo
   */
  async charger(parametres, surAnimation) {
    if (etat.mode === "direct") {
      surAnimation(await envoyerJson("api/animation", parametres));
      return envoyerJson("api/simuler", parametres);
    }
    const [resultats, trace] = await Promise.all([
      lireJson(`donnees/constellations/${nomConstellation(parametres)}/${nomVariante(parametres)}.json`),
      this.trace(parametres.altitude_km),
    ]);
    surAnimation({ ...resultats.animation, trace });
    return resultats.simulation;
  },
};

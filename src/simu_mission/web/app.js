/* ===========================================================================
   Démarrage de la page et onglets. Voir commun.js pour l'organisation des scripts.
   =========================================================================== */

"use strict";

/** Affiche un onglet et dessine son contenu (les graphiques ont besoin de leur largeur réelle). */
function choisirOnglet(id) {
  for (const onglet of document.querySelectorAll('[role="tab"]')) {
    const actif = onglet.id === id;
    onglet.setAttribute("aria-selected", String(actif));
    onglet.tabIndex = actif ? 0 : -1;
    $(onglet.getAttribute("aria-controls")).hidden = !actif;
  }
  $("bilan-fixe").hidden = id !== "onglet-carte" || !etat.simulation;
  if (id === "onglet-monte-carlo") afficherMonteCarlo();
  if (id === "onglet-comparaison") afficherComparaison();
  if (id === "onglet-comprendre") afficherComprendre();
  if (id === "onglet-carte" && etat.redessinerAuRetour) surRedimensionnement();
}

/** Clic sur un onglet, ou flèches gauche et droite pour passer de l'un à l'autre. */
function preparerOnglets() {
  const onglets = [...document.querySelectorAll('[role="tab"]')];
  onglets.forEach((onglet, i) => {
    onglet.addEventListener("click", () => choisirOnglet(onglet.id));
    onglet.addEventListener("keydown", (evenement) => {
      const pas = { ArrowRight: 1, ArrowLeft: -1 }[evenement.key];
      if (!pas) return;
      const suivant = onglets[(i + pas + onglets.length) % onglets.length];
      suivant.focus();
      choisirOnglet(suivant.id);
    });
  });
  // Liens vers un onglet placés dans les textes
  document.querySelectorAll("[data-onglet]").forEach((lien) =>
    lien.addEventListener("click", () => { choisirOnglet(lien.dataset.onglet); window.scrollTo(0, 0); }));
}

/**
 * Redessine ce qui dépend de la largeur de l'écran (rotation du téléphone, fenêtre redimensionnée).
 * Si la carte est cachée (autre onglet affiché), sa largeur vaut 0 : on attend son retour.
 */
function surRedimensionnement() {
  afficherMonteCarlo();
  if (!$("vue-comparaison").hidden && etat.simulation) dessinerNuage();
  if (!etat.carte) return;
  if ($("svg-carte").getBoundingClientRect().width === 0) {
    etat.redessinerAuRetour = true;
    return;
  }
  etat.redessinerAuRetour = false;
  creerCarte(etat.carte.terres);
  if (etat.animation) dessinerAnimation();
  if (etat.simulation) afficherObjectifs();
}

/** Complète les définitions qui citent des valeurs du scénario : le fichier de configuration fait foi. */
function completerLexique(s) {
  const enPourcent = (p) => nombreFr(p * 100, 0);
  LEXIQUE.imprevus.texte = `Chaque satellite a ${enPourcent(s.probabilite_panne_satellite)} % de risque d'être en panne pendant toute la semaine, ` +
    `et ${enPourcent(1 - s.probabilite_detection_passage)} % des passages ne repèrent pas le navire. Sans cette option, tout fonctionne parfaitement.`;
  LEXIQUE.mouvement.texte = "Chaque navire enchaîne des trajets en ligne droite vers des destinations tirées au sort dans la zone, " +
    `entre ${s.vitesse_noeuds[0]} et ${s.vitesse_noeuds[1]} nœuds (${nombreFr(s.vitesse_noeuds[0] * 1.852, 0)} à ${nombreFr(s.vitesse_noeuds[1] * 1.852, 0)} km/h).`;
  LEXIQUE.delai.texte = `Passé ce délai, l'information arrive trop tard pour servir. Ici, un navire doit être repéré en moins de ${dureeLisible(s.delai_acces_h * 60)}.`;
}

/** Démarrage : mode, configuration, fond de carte, puis première constellation. */
async function demarrer() {
  try {
    etat.mode = await source.detecter();
    [etat.config, etat.synthese] = await Promise.all([source.configurations(), source.synthese()]);
  } catch (erreur) {
    $("mission").textContent = `Impossible de charger le scénario : ${erreur.message}`;
    return;
  }
  document.body.classList.add(`mode-${etat.mode}`);   // repère pour style.css

  const s = etat.config.scenario;
  s.zone = orienterPourD3(s.zone);   // une seule fois : toute la carte utilise la zone orientée
  $("mission").textContent = `Placez vos satellites pour que chaque navire de la zone soit repéré en moins de ${dureeLisible(s.delai_acces_h * 60)}.`;
  completerLexique(s);

  // Fond de carte : si le téléchargement échoue, la carte reste utilisable sans les terres
  const terres = await lireJson(URL_FOND_DE_CARTE)
    .then((topo) => topojson.feature(topo, topo.objects.land))
    .catch(() => null);

  preparerFormulaire();
  preparerCarte();
  preparerResultats();
  preparerComprendre();
  preparerBulles();
  preparerVisite();
  preparerOnglets();
  afficherHypotheses();
  creerCarte(terres);

  let minuterie = null;
  window.addEventListener("resize", () => { clearTimeout(minuterie); minuterie = setTimeout(surRedimensionnement, 200); });

  await lancer();
  // Lecture automatique, sauf si l'utilisateur a demandé à réduire les animations
  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) basculerLecture(true);
  if (etat.simulation && premiereVisite()) ouvrirVisite();
}

demarrer();

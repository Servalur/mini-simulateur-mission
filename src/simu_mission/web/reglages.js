/* ===========================================================================
   Panneau « Votre constellation » : curseurs, options, coût, et lancement.

   En vitrine, chaque curseur parcourt une liste de valeurs (la grille précalculée) et le
   résultat s'affiche dès qu'on le bouge. En direct, les curseurs sont continus et le bouton
   « Lancer la simulation » déclenche le calcul sur le serveur.
   =========================================================================== */

"use strict";

/* ---------------------------------------------------------------------------
   Curseurs
   --------------------------------------------------------------------------- */

// En vitrine : valeurs possibles de chaque curseur. Le curseur porte alors le rang dans la liste.
const valeursPermises = {};

/** Valeur choisie avec un curseur, que celui-ci porte la valeur ou son rang dans une liste. */
function lireCurseur(id) {
  const brut = Number($(id).value);
  return valeursPermises[id] ? valeursPermises[id][brut] : brut;
}

/** Place un curseur sur une valeur (la plus proche, si la liste ne la contient pas). */
function ecrireCurseur(id, valeur) {
  const liste = valeursPermises[id];
  $(id).value = liste ? d3.leastIndex(liste, (a, b) => Math.abs(a - valeur) - Math.abs(b - valeur)) : valeur;
}

/** Réduit un curseur à une liste de valeurs (mode vitrine). */
function limiterCurseur(id, liste) {
  valeursPermises[id] = liste;
  Object.assign($(id), { min: 0, max: liste.length - 1, step: 1 });
}

// Format d'affichage de la valeur à côté de chaque curseur
const FORMATS_CURSEURS = {
  "plans": (v) => `${v}`,
  "par-plan": (v) => `${v}`,
  "altitude": (v) => `${v} km`,
  "phasage": (v) => `${v}`,
  "inclinaison": (v) => `${nombreFr(v, 1)}°`,
  "masque": (v) => `${v}°`,
  "champ": (v) => `±${v}°`,
  "delai": (v) => dureeLisible(v * 60),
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

/** Met à jour ce qui dépend d'un autre réglage, puis les valeurs affichées. */
function mettreAJourFormulaire() {
  const plans = lireCurseur("plans");

  if (etat.mode === "direct") {
    const bornes = etat.config.bornes;
    // Satellites par orbite : le total doit rester dans les bornes de l'API
    $("par-plan").max = Math.max(1, Math.floor(bornes.nombre_satellites[1] / plans));
    // Phasage de Walker : 0 ≤ f < nombre d'orbites
    $("phasage").max = Math.max(0, plans - 1);
    $("phasage").disabled = plans === 1;
    // Tirages : le serveur refuse au-delà du budget satellites × tirages
    const total = plans * lireCurseur("par-plan");
    $("tirages").max = Math.min(bornes.n_tirages[1], Math.floor(bornes.budget_satellites_tirages / total));
    // Curseurs actifs ou non selon les cases à cocher
    $("bloc-inclinaison").hidden = $("heliosynchrone").checked;
    $("champ").disabled = $("champ-illimite").checked;
  }

  // Avec une seule orbite, il n'y a rien à répartir : étoile et delta sont identiques
  document.querySelectorAll('input[name="motif"]').forEach((bouton) => { bouton.disabled = plans === 1; });
  $("aide-motif").hidden = plans !== 1;

  for (const [id, format] of Object.entries(FORMATS_CURSEURS)) $(`val-${id}`).textContent = format(lireCurseur(id));
  if ($("champ-illimite").checked) $("val-champ").textContent = "non limitant";
  const total = plans * lireCurseur("par-plan");
  $("total-satellites").textContent = `${pluriel(total, "satellite")} au total`;
}

/** Réglages choisis, au format attendu par l'API (voir api.py). */
function lireParametres() {
  const plans = lireCurseur("plans");
  const commun = {
    nombre_satellites: plans * lireCurseur("par-plan"),
    nombre_plans: plans,
    etalement_raan_deg: plans === 1 ? 180 : Number(document.querySelector('input[name="motif"]:checked').value),
    altitude_km: lireCurseur("altitude"),
    navires_mobiles: $("navires-mobiles").checked,
    imprevus: $("imprevus").checked,
  };
  if (etat.mode === "vitrine") {
    // Réglages fixes de la grille, identiques pour toutes ses constellations (voir exporter_vitrine.py)
    const reference = etat.config.architectures[0].parametres;
    return {
      ...commun,
      phasage: Math.min(1, plans - 1),
      inclinaison: reference.inclinaison,
      masque_elevation_deg: reference.masque_elevation_deg,
      demi_angle_champ_deg: reference.demi_angle_champ_deg,
    };
  }
  return {
    ...commun,
    phasage: Math.min(lireCurseur("phasage"), plans - 1),
    inclinaison: $("heliosynchrone").checked ? "heliosynchrone" : lireCurseur("inclinaison"),
    masque_elevation_deg: lireCurseur("masque"),
    demi_angle_champ_deg: $("champ-illimite").checked ? null : lireCurseur("champ"),
    delai_acces_h: lireCurseur("delai"),
    n_tirages: lireCurseur("tirages"),
  };
}

/** Place les réglages sur ceux d'une constellation. Les options absentes gardent leur valeur. */
function ecrireParametres(p) {
  document.querySelector(`input[name="motif"][value="${p.etalement_raan_deg}"]`).checked = true;
  ecrireCurseur("plans", p.nombre_plans);
  if (etat.mode === "direct") mettreAJourFormulaire();   // élargit d'abord les bornes qui en dépendent
  ecrireCurseur("par-plan", p.nombre_satellites / p.nombre_plans);
  ecrireCurseur("altitude", p.altitude_km);
  ecrireCurseur("phasage", p.phasage);
  if (p.inclinaison !== undefined) {
    $("heliosynchrone").checked = p.inclinaison === "heliosynchrone";
    if (p.inclinaison !== "heliosynchrone") ecrireCurseur("inclinaison", p.inclinaison);
  }
  if (p.masque_elevation_deg !== undefined) ecrireCurseur("masque", p.masque_elevation_deg);
  if (p.demi_angle_champ_deg !== undefined) {
    $("champ-illimite").checked = p.demi_angle_champ_deg === null;
    if (p.demi_angle_champ_deg !== null) ecrireCurseur("champ", p.demi_angle_champ_deg);
  }
  if (p.navires_mobiles !== undefined) $("navires-mobiles").checked = p.navires_mobiles;
  if (p.imprevus !== undefined) $("imprevus").checked = p.imprevus;
  mettreAJourFormulaire();
  $("exemple").value = exempleCorrespondant();
}

/** Nom de l'exemple qui correspond exactement aux réglages, ou "" s'il n'y en a pas. */
function exempleCorrespondant() {
  const p = lireParametres();
  return etat.config.architectures.find((a) => memeArchitecture(a.parametres, p))?.nom ?? "";
}

/** Affiche une constellation choisie ailleurs dans la page (guide, comparaison, onglet Comprendre). */
function afficherConstellation(parametres) {
  ecrireParametres(parametres);
  choisirOnglet("onglet-carte");
  return lancer();
}

/** Prépare le panneau : bornes ou grille, exemples, et réaction aux changements. */
function preparerFormulaire() {
  const config = etat.config;

  if (etat.mode === "vitrine") {
    limiterCurseur("plans", config.grille.nombre_plans);
    limiterCurseur("par-plan", config.grille.satellites_par_plan);
    limiterCurseur("altitude", config.grille.altitude_km);
    $("lancer").hidden = true;             // le résultat s'affiche dès qu'on bouge un réglage
    $("reglages-avances").hidden = true;   // ces réglages ne sont pas dans la grille
  } else {
    appliquerBornes(config.bornes);
    ecrireCurseur("delai", config.scenario.delai_acces_h);
    ecrireCurseur("tirages", config.bornes.tirages_par_defaut);
  }

  $("exemple").innerHTML = `<option value="">Réglage personnel</option>` + config.architectures.map((a) =>
    `<option value="${a.nom}">${descriptionConstellation(a.parametres)}</option>`).join("");

  // Choisir un exemple place les réglages et l'affiche aussitôt
  $("exemple").addEventListener("change", () => {
    const exemple = config.architectures.find((a) => a.nom === $("exemple").value);
    if (exemple) { ecrireParametres(exemple.parametres); lancer(); }
  });

  // Toucher un réglage met à jour les valeurs affichées ; en vitrine, il affiche aussi le résultat.
  // Courte attente (120 ms) : un curseur glissé ne demande que la position où il s'arrête.
  // (la liste des exemples envoie aussi « input » avant « change » : on l'ignore ici)
  let minuterie = null;
  $("formulaire").addEventListener("input", (evenement) => {
    if (evenement.target.id === "exemple") return;
    mettreAJourFormulaire();
    $("exemple").value = exempleCorrespondant();
    if (etat.mode === "vitrine") {
      clearTimeout(minuterie);
      minuterie = setTimeout(lancer, 120);
    }
  });
  $("formulaire").addEventListener("submit", (evenement) => { evenement.preventDefault(); lancer(); });

  const initiale = config.architectures.find((a) => a.nom === ARCHITECTURE_INITIALE) || config.architectures[0];
  ecrireParametres(initiale.parametres);
}

/* ---------------------------------------------------------------------------
   Lancement
   --------------------------------------------------------------------------- */

/** Charge ou calcule la constellation réglée, puis met à jour toute la page. */
async function lancer() {
  const generation = ++etat.generation;   // toute réponse d'une demande antérieure sera ignorée
  const parametres = lireParametres();
  const message = $("etat-calcul");

  $("lancer").disabled = true;
  message.classList.remove("erreur");
  $("panneau-verdicts").classList.add("en-calcul");

  // En direct, compteur de secondes pendant le calcul, pour montrer que le serveur travaille
  const debut = performance.now();
  const afficherAttente = () => {
    message.textContent = etat.mode === "direct"
      ? `Simulation de ${parametres.n_tirages} semaines… ${Math.round((performance.now() - debut) / 1000)} s`
      : "";
  };
  afficherAttente();
  const minuterie = setInterval(afficherAttente, 1000);

  try {
    const simulation = await source.charger(parametres, (animation) => {
      if (generation !== etat.generation) return;
      etat.animation = animation;
      etat.parametres = parametres;
      dessinerAnimation();
    });
    if (generation !== etat.generation) return;
    etat.simulationPrecedente = etat.simulation;
    etat.simulation = simulation;
    etat.essais.set(cleEssai(parametres), { parametres, simulation });
    afficherResultats();
    message.textContent = etat.mode === "direct" ? `Calculé en ${nombreFr(simulation.duree_calcul_s, 1)} s.` : "";
  } catch (erreur) {
    if (generation !== etat.generation) return;
    message.textContent = etat.mode === "direct"
      ? `Calcul impossible : ${erreur.message}`
      : "Ces résultats n'ont pas pu être téléchargés. Vérifiez votre connexion, puis bougez un réglage.";
    message.classList.add("erreur");
  } finally {
    clearInterval(minuterie);
    if (generation === etat.generation) {
      $("lancer").disabled = false;
      $("panneau-verdicts").classList.remove("en-calcul");
    }
  }
}

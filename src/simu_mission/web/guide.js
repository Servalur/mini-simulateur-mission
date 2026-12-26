/* ===========================================================================
   Aide à la première visite : bulles de définition et visite guidée.
   =========================================================================== */

"use strict";

/* ---------------------------------------------------------------------------
   Bulles de définition
   Tout élément qui porte data-terme="…" ouvre la définition correspondante de LEXIQUE :
   au survol, au clavier (focus) ou au toucher. Une seule bulle pour toute la page.
   --------------------------------------------------------------------------- */

/** Affiche la définition d'un terme à côté de l'élément qui l'a demandée. */
function ouvrirBulle(declencheur) {
  const terme = LEXIQUE[declencheur.dataset.terme];
  if (!terme) return;
  const bulle = $("bulle");
  bulle.innerHTML = `<strong>${terme.titre}</strong><p>${terme.texte}</p>`;
  bulle.hidden = false;
  declencheur.setAttribute("aria-describedby", "bulle");
  // Sous l'élément, ou au-dessus s'il n'y a pas la place ; toujours entière dans l'écran
  const cible = declencheur.getBoundingClientRect();
  const { width: largeur, height: hauteur } = bulle.getBoundingClientRect();
  const gauche = Math.max(8, Math.min(cible.left + cible.width / 2 - largeur / 2, document.documentElement.clientWidth - largeur - 8));
  const dessous = cible.bottom + 8 + hauteur <= window.innerHeight;
  bulle.style.left = `${gauche}px`;
  bulle.style.top = `${dessous ? cible.bottom + 8 : Math.max(8, cible.top - hauteur - 8)}px`;
}

/** Ferme la bulle. */
function fermerBulle() {
  $("bulle").hidden = true;
  document.querySelector('[aria-describedby="bulle"]')?.removeAttribute("aria-describedby");
}

/** Écoute toute la page : les éléments créés plus tard fonctionnent aussi. */
function preparerBulles() {
  const terme = (evenement) => evenement.target.closest?.("[data-terme]");
  document.addEventListener("pointerover", (e) => { if (e.pointerType === "mouse" && terme(e)) ouvrirBulle(terme(e)); });
  document.addEventListener("pointerout", (e) => { if (e.pointerType === "mouse" && terme(e)) fermerBulle(); });
  document.addEventListener("focusin", (e) => (terme(e) ? ouvrirBulle(terme(e)) : fermerBulle()));
  document.addEventListener("click", (e) => {
    const element = terme(e);
    if (!element) { fermerBulle(); return; }
    e.preventDefault();   // le « ? » d'un réglage ne doit pas actionner ce réglage
    ouvrirBulle(element);
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") fermerBulle(); });
  window.addEventListener("scroll", fermerBulle, { passive: true });
}

/* ---------------------------------------------------------------------------
   Visite guidée : cinq étapes, une par idée importante
   --------------------------------------------------------------------------- */

// Mémoire du navigateur : la visite ne s'ouvre toute seule qu'à la première venue
const CLE_VISITE_FAITE = "simu-mission-visite-faite";

/**
 * Étapes : élément mis en avant, titre, texte, et éventuellement un bouton d'action.
 * Fonction plutôt que constante, car les textes citent le scénario chargé.
 */
function etapesVisite() {
  const delai = dureeLisible(etat.config.scenario.delai_acces_h * 60);
  return [
    {
      cible: "carte", titre: "Votre mission",
      texte: `Des navires pêchent peut-être illégalement dans cette zone. Chaque rond est un navire. Vos satellites doivent repérer chacun d'eux en moins de ${delai}.`,
    },
    {
      cible: "carte", titre: "Vert : vu. Rouge : perdu de vue.",
      texte: `Les grands cercles montrent ce que voit chaque satellite. Sur leur passage, la zone devient verte. Elle vire au rouge quand personne n'est passé depuis ${delai}.`,
    },
    {
      cible: "panneau-verdicts", titre: "Quatre objectifs à atteindre",
      texte: "Le point montre votre résultat : dans le vert, l'objectif est atteint. Dans le rouge, il est manqué. Pour l'instant, cette constellation en manque trois.",
    },
    {
      cible: "choix-motif", titre: "Changez un seul réglage",
      texte: "Cette constellation a 12 satellites sur 4 orbites. Gardez-les, mais répartissez les orbites en étoile au lieu de delta, et regardez les objectifs.",
      action: {
        texte: "Passer en étoile",
        faire: () => { ecrireParametres({ ...lireParametres(), etalement_raan_deg: 180 }); return lancer(); },
        suite: "Les quatre objectifs passent au vert, avec les mêmes satellites et au même prix. L'onglet Comprendre explique pourquoi.",
      },
    },
    {
      cible: "suivi-navire", titre: "À vous de jouer",
      texte: "Bougez les curseurs et cherchez la constellation la moins chère qui atteint les 4 objectifs. Vous pouvez aussi toucher un navire sur la carte pour le suivre pendant une semaine.",
    },
  ];
}

const visite = { etapes: [], rang: 0 };

/** Ouvre la visite à la première étape, sur la constellation de départ. */
function ouvrirVisite() {
  choisirOnglet("onglet-carte");
  const initiale = etat.config.architectures.find((a) => a.nom === ARCHITECTURE_INITIALE);
  if (initiale && exempleCorrespondant() !== ARCHITECTURE_INITIALE) {
    ecrireParametres({ ...initiale.parametres, navires_mobiles: false, imprevus: false });
    lancer();
  }
  if (etat.navire !== null) choisirNavire(null);
  visite.etapes = etapesVisite();
  $("visite").hidden = false;
  montrerEtape(0);
}

/** Entoure une partie de la page et la fait défiler à l'écran (la seule entourée à la fois). */
function mettreEnAvant(id) {
  document.querySelector(".mis-en-avant")?.classList.remove("mis-en-avant");
  const cible = $(id);
  cible.classList.add("mis-en-avant");
  $("visite").classList.toggle("a-gauche", id === "panneau-verdicts");
  const calme = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Une partie plus haute que l'écran est montrée par le début, les autres sont centrées
  const block = cible.offsetHeight > window.innerHeight * 0.55 ? "start" : "center";
  cible.scrollIntoView({ block, behavior: calme ? "auto" : "smooth" });
}

/** Affiche une étape de la visite. */
function montrerEtape(rang) {
  visite.rang = rang;
  const etape = visite.etapes[rang];
  mettreEnAvant(etape.cible);

  $("visite-compteur").textContent = `${rang + 1} sur ${visite.etapes.length}`;
  $("visite-titre").textContent = etape.titre;
  $("visite-texte").textContent = etape.texte;
  $("visite-precedent").hidden = rang === 0;
  $("visite-suivant").textContent = rang === visite.etapes.length - 1 ? "Commencer" : "Suivant";
  const bouton = $("visite-action");
  bouton.hidden = !etape.action;
  if (etape.action) {
    bouton.textContent = etape.action.texte;
    bouton.onclick = async () => {
      bouton.hidden = true;
      await etape.action.faire();
      $("visite-texte").textContent = etape.action.suite;
      mettreEnAvant("panneau-verdicts");   // le résultat du changement
    };
  }
  $("visite-suivant").focus({ preventScroll: true });
}

/** Ferme la visite et retient qu'elle a été vue. */
function fermerVisite() {
  $("visite").hidden = true;
  document.querySelector(".mis-en-avant")?.classList.remove("mis-en-avant");
  // Navigation privée ou mémoire refusée : la visite se rouvrira, sans autre conséquence
  try { localStorage.setItem(CLE_VISITE_FAITE, "1"); } catch { /* rien à faire */ }
}

/** Le visiteur vient-il pour la première fois ? */
function premiereVisite() {
  try { return localStorage.getItem(CLE_VISITE_FAITE) === null; } catch { return false; }
}

/** Branche les boutons de la visite, une fois au démarrage. */
function preparerVisite() {
  $("ouvrir-visite").addEventListener("click", ouvrirVisite);
  $("visite-passer").addEventListener("click", fermerVisite);
  $("visite-precedent").addEventListener("click", () => montrerEtape(visite.rang - 1));
  $("visite-suivant").addEventListener("click", () =>
    (visite.rang === visite.etapes.length - 1 ? fermerVisite() : montrerEtape(visite.rang + 1)));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("visite").hidden) fermerVisite(); });
}

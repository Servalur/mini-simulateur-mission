/* ===========================================================================
   Résultats : objectifs, onglet Monte Carlo, onglet Comparaison, onglet Hypothèses.

   Code couleur commun : vert du bon côté de la limite, rouge du mauvais côté, ambre quand on
   ne peut pas trancher. Un symbole (✓ ✗ ?) ou un mot double toujours la couleur.
   =========================================================================== */

"use strict";

/** Met à jour tout ce qui dépend des résultats de la constellation affichée. */
function afficherResultats() {
  afficherObjectifs();
  afficherMonteCarlo();
  if (!$("vue-comparaison").hidden) afficherComparaison();
}

/** Nombre d'objectifs atteints dans une liste de verdicts. */
const nombreAtteints = (verdicts) => verdicts.filter((v) => v.statut === "CONFORME").length;

/* ---------------------------------------------------------------------------
   Objectifs (colonne de droite)
   --------------------------------------------------------------------------- */

/**
 * Dessine la jauge d'un objectif : fond vert du bon côté de la limite, rouge de l'autre, et un
 * point à la valeur obtenue, entouré de sa marge d'incertitude (souvent trop fine pour se voir).
 * @param {SVGElement} element - élément svg de la jauge
 * @param {object} v - verdict renvoyé par le paquet
 */
function dessinerJauge(element, v) {
  const svg = d3.select(element);
  svg.selectAll("*").remove();
  const largeur = element.getBoundingClientRect().width || 260;
  svg.attr("viewBox", `0 0 ${largeur} 34`);

  // Échelle : de 0 au double de la limite pour une durée, de 0 à 100 % pour une proportion.
  // Elle ne change pas d'une constellation à l'autre : on voit le point se déplacer.
  const maximum = v.unite === "h" ? 2 * v.seuil : 1;
  const x = d3.scaleLinear().domain([0, maximum]).range([4, largeur - 4]).clamp(true);
  const zones = [[0, v.seuil, v.sens === "<="], [v.seuil, maximum, v.sens === ">="]];
  for (const [debut, fin, bon] of zones) {
    svg.append("rect").attr("class", bon ? "cote-bon" : "cote-mauvais")
      .attr("x", x(debut)).attr("width", x(fin) - x(debut)).attr("y", 6).attr("height", 10);
  }
  svg.append("line").attr("class", "jauge-seuil").attr("x1", x(v.seuil)).attr("x2", x(v.seuil)).attr("y1", 2).attr("y2", 20);

  const couleur = couleurCss(`--${STATUTS[v.statut].classe}`);
  svg.append("line").attr("x1", x(v.borne_inf)).attr("x2", x(v.borne_sup)).attr("y1", 11).attr("y2", 11)
    .attr("stroke", couleur).attr("stroke-width", 4);
  svg.append("circle").attr("cx", x(v.estimation)).attr("cy", 11).attr("r", 6)
    .attr("fill", couleur).attr("stroke", couleurCss("--surface")).attr("stroke-width", 2);

  // Étiquette de la limite, gardée dans le cadre près des bords
  const ancre = x(v.seuil) > largeur - 60 ? "end" : x(v.seuil) < 60 ? "start" : "middle";
  svg.append("text").attr("class", "jauge-texte").attr("x", x(v.seuil)).attr("y", 32).attr("text-anchor", ancre)
    .text(`limite ${valeurLisible(v.seuil, v)}`);
}

/** Ce que le dernier réglage a changé pour un objectif : « 2 h 26 de mieux qu'avant ». */
function evolution(v) {
  const avant = etat.simulationPrecedente?.verdicts.find((x) => x.id === v.id);
  if (!avant) return "";
  const difference = v.estimation - avant.estimation;
  const ampleur = v.unite === "h" ? Math.abs(difference) * 60 : Math.abs(difference) * 100;
  if (ampleur < (v.unite === "h" ? 1 : 0.1)) return `<p class="evolution">Comme avant</p>`;
  const mieux = (difference < 0) === (v.sens === "<=");
  const texte = v.unite === "h" ? dureeLisible(ampleur) : `${nombreFr(ampleur, 1)} points`;
  return `<p class="evolution ${mieux ? "mieux" : "moins-bien"}">${mieux ? "▲" : "▼"} ${texte} de ${mieux ? "mieux" : "moins bien"} qu'avant</p>`;
}

/** Affiche le bilan, le coût, puis une carte par objectif. */
function afficherObjectifs() {
  const s = etat.simulation;
  const atteints = nombreAtteints(s.verdicts);
  const total = s.verdicts.length;

  // Bilan : la phrase à lire en premier
  const bilan = $("bilan");
  bilan.className = `bilan ${atteints === total ? "conforme" : "non-conforme"}`;
  bilan.innerHTML = atteints === total
    ? `<strong>Les ${total} objectifs sont atteints !</strong>`
    : `<strong>${pluriel(atteints, "objectif")} sur ${total} ${atteints > 1 ? "atteints" : "atteint"}</strong>`;
  $("cout").textContent = coutLisible(s.architecture.cout.total_meur);
  $("cout-detail").textContent = `${pluriel(s.architecture.parametres.nombre_satellites, "satellite")} : ${coutLisible(s.architecture.cout.satellites_meur)}, ` +
    `${pluriel(s.architecture.parametres.nombre_plans, "lancement")} : ${coutLisible(s.architecture.cout.lancements_meur)}`;
  $("defi").textContent = phraseDefi(atteints === total);
  $("bilan-fixe").className = `bilan-fixe ${atteints === total ? "conforme" : "non-conforme"}`;
  $("bilan-fixe").hidden = $("vue-carte").hidden;
  $("bilan-fixe-objectifs").textContent = `${atteints === total ? "✓" : "✗"} ${pluriel(atteints, "objectif")} sur ${total}`;
  $("bilan-fixe-cout").textContent = coutLisible(s.architecture.cout.total_meur);

  const liste = $("liste-verdicts");
  liste.innerHTML = "";
  for (const v of s.verdicts) {
    const statut = STATUTS[v.statut];
    const objectif = OBJECTIFS[v.metrique];
    const trancher = v.statut === "INDÉTERMINÉ" ? "trop près de la limite pour trancher" : ecartLisible(v.estimation, v);
    const element = document.createElement("li");
    element.className = `verdict ${statut.classe}`;
    element.innerHTML = `
      <div class="verdict-titre">
        <span>${objectif.titre} <button type="button" class="definition" data-terme="${objectif.terme}" aria-label="Définition : ${LEXIQUE[objectif.terme].titre}">?</button></span>
        <span class="verdict-statut">${statut.symbole} ${statut.libelle}</span>
      </div>
      <div class="verdict-valeur">${valeurLisible(v.estimation, v)} <small>${trancher}</small></div>
      <svg class="jauge" role="img" aria-label="${valeurLisible(v.estimation, v)}, limite ${limiteLisible(v)}"></svg>
      ${evolution(v)}`;
    liste.appendChild(element);
  }
  // Les jauges se dessinent une fois la liste en place : leur largeur dépend du nombre de colonnes
  liste.querySelectorAll(".jauge").forEach((jauge, i) => dessinerJauge(jauge, s.verdicts[i]));

  $("details-techniques").innerHTML = `
    <p>${s.architecture.resume} <button type="button" class="definition" data-terme="notation" aria-label="Définition : ${LEXIQUE.notation.titre}">?</button></p>
    <p>${s.scenario.n_tirages} semaines simulées, délai utile ${dureeLisible(s.scenario.delai_acces_h * 60)}, graine ${s.scenario.graine}, empreinte ${s.empreinte}.</p>
    <ul>${s.verdicts.map((v) => {
      const decimales = v.unite === "" ? 3 : 2;
      return `<li>${v.id} : ${nombreFr(v.estimation, decimales)} ${v.unite}, intervalle à ${nombreFr(v.confiance * 100, 0)} % ` +
        `[${nombreFr(v.borne_inf, decimales)} ; ${nombreFr(v.borne_sup, decimales)}], seuil ${nombreFr(v.seuil, decimales)} ${v.unite}</li>`;
    }).join("")}</ul>
    <p>Atteint si toute la marge d'incertitude respecte la limite, manqué si toute la marge la dépasse, trop juste sinon.</p>`;
}

/** Constellations de la grille qui atteignent tous les objectifs avec les options choisies, de la moins chère à la plus chère. */
function constellationsConformes() {
  if (!etat.synthese) return [];
  const variante = nomVariante(etat.parametres);
  return etat.synthese.constellations
    .filter((c) => c.resultats[variante].statuts.every((statut) => statut === "CONFORME"))
    .sort((a, b) => a.cout_meur - b.cout_meur);
}

/** Phrase d'encouragement sous le coût, selon ce que l'on vient d'obtenir. */
function phraseDefi(toutAtteint) {
  const meilleures = constellationsConformes();
  if (!toutAtteint) return "Défi : atteindre les 4 objectifs au coût le plus bas.";
  if (!meilleures.length) return "Peut-on faire aussi bien pour moins cher ?";
  return etat.simulation.architecture.cout.total_meur <= meilleures[0].cout_meur
    ? "Bravo, c'est la constellation la moins chère qui y arrive !"
    : "Bravo ! Il existe une constellation moins chère qui y arrive aussi.";
}

/* ---------------------------------------------------------------------------
   Onglet Monte Carlo
   --------------------------------------------------------------------------- */

let objectifMonteCarlo = null;   // identifiant de l'exigence affichée dans l'onglet

/** Affiche l'onglet pour l'objectif choisi (s'il est visible : les graphiques ont besoin de leur largeur). */
function afficherMonteCarlo() {
  const s = etat.simulation;
  if (!s || $("vue-monte-carlo").hidden) return;
  objectifMonteCarlo ??= s.verdicts[0].id;
  const v = s.verdicts.find((x) => x.id === objectifMonteCarlo);
  const n = s.scenario.n_tirages;

  // Un bouton par objectif, avec sa couleur et son symbole
  $("choix-objectif").innerHTML = s.verdicts.map((x) => {
    const statut = STATUTS[x.statut];
    return `<button type="button" class="${statut.classe}" aria-pressed="${x.id === v.id}" data-id="${x.id}">
      <span aria-hidden="true">${statut.symbole}</span> ${OBJECTIFS[x.metrique].court}<span class="cache"> : ${statut.libelle}</span></button>`;
  }).join("");

  // Verdict en grand : la valeur, la limite, et l'écart entre les deux
  const statut = STATUTS[v.statut];
  const verdict = $("verdict-mc");
  verdict.className = `verdict-mc ${statut.classe}`;
  const comparaison = {
    "CONFORME": `Meilleur que la limite : ${ecartLisible(v.estimation, v)}`,
    "NON CONFORME": `Moins bon que la limite : ${ecartLisible(v.estimation, v)}`,
    "INDÉTERMINÉ": "Trop près de la limite pour trancher",
  }[v.statut];
  verdict.innerHTML = `
    <p class="verdict-mc-titre"><span aria-hidden="true">${statut.symbole}</span> ${comparaison}</p>
    <p>${OBJECTIFS[v.metrique].phrase(valeurLisible(v.estimation, v))}. Il fallait ${limiteLisible(v)}.</p>`;
  const { navires_mobiles: mobiles, imprevus } = etat.parametres;
  $("constellation-mc").textContent = `${descriptionConstellation(s.architecture.parametres)}, ` +
    `navires ${mobiles ? "en mouvement" : "immobiles"}, ${imprevus ? "avec" : "sans"} imprévus. ${n} semaines simulées.`;

  // Graphique 1 : la répartition des semaines, d'un coup d'œil puis en détail
  const valeurs = s.tirages[v.metrique];
  const bonnes = valeurs.filter((x) => respecteLimite(x, v)).length;
  const mauvaises = valeurs.length - bonnes;
  const respecter = (nombre) => (nombre > 1 ? "respectent" : "respecte");
  $("barre-semaines").innerHTML = [
    ["bon", bonnes, `${pluriel(bonnes, "semaine")} ${respecter(bonnes)} la limite`],
    ["mauvais", mauvaises, `${pluriel(mauvaises, "semaine")} ne ${bonnes ? "la " : ""}${respecter(mauvaises)} pas${bonnes ? "" : " la limite"}`],
  ].filter(([, nombre]) => nombre > 0)
    .map(([classe, nombre, texte]) => `<p class="${classe}" style="--part:${nombre / valeurs.length}">${texte}</p>`).join("");
  $("phrase-histogramme").textContent =
    `Chaque barre compte les semaines qui ont donné cette valeur. ` +
    (mauvaises === 0 ? "Toutes sont du bon côté de la limite : le résultat est régulier."
      : bonnes === 0 ? "Toutes sont du mauvais côté de la limite : ce n'est pas de la malchance, c'est la constellation."
        : `Les semaines se partagent des deux côtés de la limite : selon la semaine, on réussit ou non.`);
  dessinerHistogramme(valeurs, v);

  // Graphique 2 : a-t-on simulé assez de semaines pour conclure ?
  $("phrase-convergence").textContent = {
    "CONFORME": "Le trait est la moyenne, la bande sa marge d'incertitude. Toute la bande est dans le vert : on a simulé assez de semaines pour conclure, l'objectif est atteint.",
    "NON CONFORME": "Le trait est la moyenne, la bande sa marge d'incertitude. Toute la bande est dans le rouge : simuler plus de semaines n'y changerait rien, il faut changer la constellation.",
    "INDÉTERMINÉ": "Le trait est la moyenne, la bande sa marge d'incertitude. La limite passe dans la bande : il faudrait simuler plus de semaines, ou se donner de la marge avec une autre constellation.",
  }[v.statut];
  dessinerConvergence(s.convergence[v.id], v);
}

/**
 * Graduations rondes d'un axe : multiples de 5, 10, 15, 30 min… ou de 5, 10 points de pourcentage.
 * @param {number[]} domaine - valeurs extrêmes de l'axe (heures, ou proportion)
 * @param {number} nombre - nombre maximal de graduations
 * @param {string} unite - "h" ou "" (proportion)
 */
function graduationsRondes([mini, maxi], nombre, unite) {
  const pasRonds = unite === "h" ? [1, 2, 5, 10, 15, 30, 60, 120, 240, 480, 960, 1920].map((p) => p / 60) : [0.01, 0.02, 0.05, 0.1, 0.2, 0.5];
  const pas = pasRonds.find((p) => (maxi - mini) / p <= nombre) ?? pasRonds.at(-1);
  return d3.range(Math.ceil(mini / pas - 1e-9), Math.floor(maxi / pas + 1e-9) + 1).map((k) => k * pas);
}

/** Teinte le fond d'un graphique en vert du bon côté de la limite et en rouge de l'autre, avec une étiquette. */
function teinterCotes(svg, { x0, x1, y0, y1, limite, bonAvant, vertical }) {
  const cotes = vertical
    ? [[x0, y0, x1 - x0, limite - y0, !bonAvant], [x0, limite, x1 - x0, y1 - limite, bonAvant]]     // dessus, dessous
    : [[x0, y0, limite - x0, y1 - y0, bonAvant], [limite, y0, x1 - limite, y1 - y0, !bonAvant]];    // gauche, droite
  for (const [x, y, largeur, hauteur, bon] of cotes) {
    if (largeur <= 0 || hauteur <= 0) continue;
    svg.append("rect").attr("class", bon ? "cote-bon" : "cote-mauvais")
      .attr("x", x).attr("y", y).attr("width", largeur).attr("height", hauteur);
  }
}

/**
 * Histogramme des valeurs par semaine. Les classes sont calées sur la limite : aucune barre
 * n'est à cheval, chacune est donc franchement verte ou franchement rouge.
 */
function dessinerHistogramme(valeurs, v) {
  const svg = d3.select("#svg-histogramme");
  svg.selectAll("*").remove();
  const { width: largeur, height: hauteur } = svg.node().getBoundingClientRect();
  const m = { haut: 24, droite: 24, bas: 40, gauche: 40 };
  svg.attr("viewBox", `0 0 ${largeur} ${hauteur}`);

  // Largeur d'une classe : une valeur ronde (en minutes, ou en points de pourcentage)
  const [mini, maxi] = d3.extent([...valeurs, v.seuil]);
  const etendue = Math.max(maxi - mini, v.unite === "h" ? 0.25 : 0.05);
  const pasPossibles = v.unite === "h" ? [1, 2, 5, 10, 15, 30, 60, 120, 240, 480, 960].map((p) => p / 60) : [0.01, 0.02, 0.05, 0.1];
  const pas = pasPossibles.find((p) => etendue / p <= 24) ?? pasPossibles.at(-1);
  const premier = Math.floor((mini - v.seuil) / pas + 1e-9) - 1;
  const dernier = Math.ceil((maxi - v.seuil) / pas - 1e-9) + 1;
  const maximum = v.unite === "h" ? Infinity : 1 + 1e-9;                       // pas de classe au-delà de 100 %
  const bornes = d3.range(premier, dernier + 1).map((k) => v.seuil + k * pas).filter((b) => b >= -1e-9 && b <= maximum);
  const x = d3.scaleLinear().domain([bornes[0], bornes.at(-1)]).range([m.gauche, largeur - m.droite]);

  // Une valeur égale à la limite va du bon côté, comme dans la règle de décision
  const rang = (valeur) => {
    const position = (valeur - v.seuil) / pas;
    return v.sens === "<=" ? Math.ceil(position - 1e-9) - 1 : Math.floor(position + 1e-9);
  };
  const effectifs = d3.rollup(valeurs, (groupe) => groupe.length, rang);
  const barres = [...effectifs].map(([k, nombre]) => ({
    debut: v.seuil + k * pas, fin: Math.min(v.seuil + (k + 1) * pas, bornes.at(-1)), nombre,
    bon: v.sens === "<=" ? k < 0 : k >= 0,
  })).map((b) => (b.fin <= b.debut ? { ...b, debut: b.debut - pas, fin: b.debut } : b));   // 100 % pile : dernière classe
  const y = d3.scaleLinear().domain([0, d3.max(barres, (b) => b.nombre)]).nice().range([hauteur - m.bas, m.haut]);

  teinterCotes(svg, { x0: m.gauche, x1: largeur - m.droite, y0: m.haut, y1: hauteur - m.bas, limite: x(v.seuil), bonAvant: v.sens === "<=" });
  svg.append("g").selectAll("rect").data(barres).join("rect").attr("class", (b) => (b.bon ? "barre-bonne" : "barre-mauvaise"))
    .attr("x", (b) => x(b.debut) + 1).attr("width", (b) => Math.max(2, x(b.fin) - x(b.debut) - 2))
    .attr("y", (b) => y(b.nombre)).attr("height", (b) => y(0) - y(b.nombre));
  svg.append("line").attr("class", "seuil").attr("x1", x(v.seuil)).attr("x2", x(v.seuil)).attr("y1", m.haut - 6).attr("y2", hauteur - m.bas);
  const ancre = x(v.seuil) > largeur - 90 ? "end" : x(v.seuil) < m.gauche + 60 ? "start" : "middle";
  svg.append("text").attr("class", "seuil-texte").attr("x", x(v.seuil)).attr("y", 13).attr("text-anchor", ancre)
    .text(`limite ${valeurLisible(v.seuil, v)}`);

  svg.append("g").attr("class", "axe").attr("transform", `translate(0, ${hauteur - m.bas})`)
    .call(d3.axisBottom(x).tickValues(graduationsRondes(x.domain(), Math.max(3, largeur / 75), v.unite)).tickFormat((d) => valeurLisible(d, v)));
  svg.append("g").attr("class", "axe").attr("transform", `translate(${m.gauche}, 0)`)
    .call(d3.axisLeft(y).ticks(5).tickFormat((d) => (Number.isInteger(d) ? d : "")));
  svg.append("text").attr("class", "jauge-texte").attr("x", largeur - m.droite).attr("y", hauteur - 5).attr("text-anchor", "end")
    .text(`${OBJECTIFS[v.metrique].court.toLowerCase()}, semaine par semaine`);
}

/** Moyenne et marge d'incertitude après 1, 2, … n semaines, sur fond vert et rouge. */
function dessinerConvergence(courbe, v) {
  const svg = d3.select("#svg-convergence");
  svg.selectAll("*").remove();
  const { width: largeur, height: hauteur } = svg.node().getBoundingClientRect();
  const m = { haut: 12, droite: 14, bas: 40, gauche: 62 };
  svg.attr("viewBox", `0 0 ${largeur} ${hauteur}`);

  const points = courbe.estimation.map((e, i) => ({ n: i + 1, e, inf: courbe.borne_inf[i], sup: courbe.borne_sup[i] }));
  const [bas, haut] = d3.extent(points.flatMap((p) => [p.e, p.inf, p.sup]).filter((x) => x !== null).concat(v.seuil));
  // Marge autour des valeurs, pour que les deux côtés de la limite restent visibles
  const marge = Math.max((haut - bas) * 0.18, v.unite === "h" ? 1 / 60 : 0.005);
  const domaine = [Math.max(0, bas - marge), v.unite === "h" ? haut + marge : Math.min(1, haut + marge)];
  const x = d3.scaleLinear().domain([1, Math.max(2, points.length)]).range([m.gauche, largeur - m.droite]);
  const y = d3.scaleLinear().domain(domaine).range([hauteur - m.bas, m.haut]);

  teinterCotes(svg, { x0: m.gauche, x1: largeur - m.droite, y0: m.haut, y1: hauteur - m.bas, limite: y(v.seuil), bonAvant: v.sens === "<=", vertical: true });
  const couleur = couleurCss(`--${STATUTS[v.statut].classe}`);
  svg.append("path").attr("class", "bande").attr("fill", couleur).attr("d", d3.area()
    .defined((p) => p.inf !== null).x((p) => x(p.n)).y0((p) => y(p.inf)).y1((p) => y(p.sup))(points));
  svg.append("path").attr("class", "courbe").attr("stroke", couleur).attr("d", d3.line().x((p) => x(p.n)).y((p) => y(p.e))(points));
  svg.append("line").attr("class", "seuil").attr("x1", x.range()[0]).attr("x2", x.range()[1]).attr("y1", y(v.seuil)).attr("y2", y(v.seuil));
  // Étiquettes : la limite, et le sens des couleurs, du côté opposé à la courbe
  const courbeDessus = points.at(-1).e > v.seuil;
  svg.append("text").attr("class", "seuil-texte").attr("x", x.range()[1] - 6).attr("text-anchor", "end")
    .attr("y", y(v.seuil) + (courbeDessus ? 15 : -7)).text(`limite ${valeurLisible(v.seuil, v)}`);

  svg.append("g").attr("class", "axe").attr("transform", `translate(0, ${hauteur - m.bas})`)
    .call(d3.axisBottom(x).ticks(Math.min(8, points.length)).tickFormat(d3.format("d")));
  svg.append("g").attr("class", "axe").attr("transform", `translate(${m.gauche}, 0)`)
    .call(d3.axisLeft(y).tickValues(graduationsRondes(domaine, 7, v.unite)).tickFormat((d) => valeurLisible(d, v)));
  svg.append("text").attr("class", "jauge-texte").attr("x", largeur - m.droite).attr("y", hauteur - 5).attr("text-anchor", "end")
    .text("nombre de semaines simulées");
}

/* ---------------------------------------------------------------------------
   Onglet Comparaison
   --------------------------------------------------------------------------- */

/** Constellations à placer sur le graphique : toute la grille en vitrine, exemples et essais en direct. */
function constellationsComparees() {
  if (etat.synthese) {
    const variante = nomVariante(etat.parametres);
    const reference = etat.config.architectures[0].parametres;
    const rangTrou = etat.config.exigences.findIndex((e) => e.metrique === "trou_max_p95_h");
    return etat.synthese.constellations.map((c) => ({
      parametres: {
        ...reference,
        nombre_satellites: c.nombre_plans * c.satellites_par_plan, nombre_plans: c.nombre_plans,
        phasage: Math.min(1, c.nombre_plans - 1), etalement_raan_deg: c.etalement_raan_deg, altitude_km: c.altitude_km,
      },
      cout: c.cout_meur,
      trou_h: c.resultats[variante].estimations[rangTrou],
      atteints: c.resultats[variante].statuts.filter((statut) => statut === "CONFORME").length,
    }));
  }
  // En direct : seulement les essais faits dans les mêmes conditions, sinon la comparaison serait faussée
  const conditions = ["navires_mobiles", "imprevus", "delai_acces_h", "n_tirages"];
  const memesConditions = (p) => conditions.every((cle) => p[cle] === etat.parametres[cle]);
  return [...etat.essais.values()].filter((e) => memesConditions(e.parametres)).map(({ simulation: s }) => ({
    parametres: s.architecture.parametres,
    cout: s.architecture.cout.total_meur,
    trou_h: s.verdicts.find((v) => v.metrique === "trou_max_p95_h").estimation,
    atteints: nombreAtteints(s.verdicts),
  }));
}

/** Affiche le graphique coût / trou, le défi, puis le tableau des exemples. */
async function afficherComparaison() {
  if (!etat.simulation) return;
  $("reponse-defi").hidden = true;
  dessinerNuage();
  const conformes = constellationsConformes();
  $("phrase-nuage").textContent = etat.synthese
    ? conformes.length
      ? `${conformes.length} constellations sur ${etat.synthese.constellations.length} atteignent les 4 objectifs avec ces conditions. Saurez-vous trouver la moins chère ?`
      : "Avec ces conditions, aucune constellation de la grille n'atteint les 4 objectifs."
    : "Le graphique montre les exemples et les constellations que vous avez essayées.";
  $("voir-reponse").hidden = conformes.length === 0;
  await remplirTableauExemples();
  if (!etat.synthese) dessinerNuage();   // en direct, les exemples viennent d'être calculés
}

/** Nuage de points : coût en abscisse, plus long trou en ordonnée, un symbole par constellation. */
function dessinerNuage() {
  const svg = d3.select("#svg-nuage");
  svg.selectAll("*").remove();
  const { width: largeur, height: hauteur } = svg.node().getBoundingClientRect();
  if (largeur === 0) return;
  const m = { haut: 14, droite: 26, bas: 42, gauche: 56 };
  svg.attr("viewBox", `0 0 ${largeur} ${hauteur}`);

  const donnees = constellationsComparees();
  const limite = limiteTrou() / 60;
  const x = d3.scaleLinear().domain([0, d3.max(donnees, (d) => d.cout)]).nice().range([m.gauche, largeur - m.droite]);
  // Échelle logarithmique : les trous vont de 2 h à plusieurs jours
  const [mini, maxi] = d3.extent([...donnees.map((d) => d.trou_h), limite]);
  const y = d3.scaleLog().domain([mini / 1.15, maxi * 1.15]).range([hauteur - m.bas, m.haut]);

  teinterCotes(svg, { x0: m.gauche, x1: largeur - m.droite, y0: m.haut, y1: hauteur - m.bas, limite: y(limite), bonAvant: true, vertical: true });
  svg.append("line").attr("class", "seuil").attr("x1", m.gauche).attr("x2", largeur - m.droite).attr("y1", y(limite)).attr("y2", y(limite));
  svg.append("text").attr("class", "seuil-texte").attr("x", largeur - m.droite - 6).attr("y", y(limite) - 7).attr("text-anchor", "end")
    .text(`limite ${dureeLisible(limite * 60)}`);
  svg.append("g").attr("class", "axe").attr("transform", `translate(0, ${hauteur - m.bas})`)
    .call(d3.axisBottom(x).ticks(Math.min(8, largeur / 80)).tickFormat((d) => `${d} M€`));
  svg.append("g").attr("class", "axe").attr("transform", `translate(${m.gauche}, 0)`)
    .call(d3.axisLeft(y).tickValues([1, 2, 4, 8, 16, 32, 64, 128].filter((h) => h >= mini / 1.15 && h <= maxi * 1.15)).tickFormat((h) => `${h} h`));
  svg.append("text").attr("class", "jauge-texte").attr("x", largeur - m.droite).attr("y", hauteur - 4).attr("text-anchor", "end").text("coût fictif");

  // Étoile pour « étoile », triangle pour « delta » ; plein et vert quand tous les objectifs sont atteints
  const total = etat.config.exigences.length;
  const symbole = (d) => d3.symbol(d.parametres.etalement_raan_deg === 180 ? d3.symbolStar : d3.symbolTriangle, (d.atteints === total ? 95 : 62) * (largeur < 500 ? 0.5 : 1))();
  const courant = (d) => d.parametres.nombre_satellites === etat.parametres.nombre_satellites
    && ["nombre_plans", "etalement_raan_deg", "altitude_km"].every((cle) => d.parametres[cle] === etat.parametres[cle]);
  const points = svg.append("g").selectAll("path").data(d3.sort(donnees, (d) => d.atteints)).join("path")
    .attr("class", (d) => `point ${d.atteints === total ? "conforme" : "non-conforme"}`)
    .attr("transform", (d) => `translate(${x(d.cout)}, ${y(d.trou_h)})`).attr("d", symbole);
  svg.append("g").selectAll("circle").data(donnees.filter(courant)).join("circle").attr("class", "point-courant")
    .attr("cx", (d) => x(d.cout)).attr("cy", (d) => y(d.trou_h)).attr("r", 11);

  // Le détail s'écrit sous le graphique : lisible au doigt comme à la souris
  const detail = $("detail-nuage");
  const decrire = (d) => `${descriptionConstellation(d.parametres)} : ${coutLisible(d.cout)}, plus long trou ${dureeLisible(d.trou_h * 60)}, ${pluriel(d.atteints, "objectif")} sur ${total}.`;
  const actuelle = donnees.find(courant);
  detail.textContent = actuelle ? `Entourée, votre constellation : ${decrire(actuelle)}` : "Cliquez sur un symbole pour voir le détail.";
  // Le symbole le plus proche du pointeur, plutôt que celui qui est exactement dessous
  const proche = (evenement) => {
    const [px, py] = d3.pointer(evenement, svg.node());
    const trouve = d3.least(donnees, (d) => Math.hypot(x(d.cout) - px, y(d.trou_h) - py));
    return trouve && Math.hypot(x(trouve.cout) - px, y(trouve.trou_h) - py) < 24 ? trouve : null;
  };
  // Survoler un symbole montre son détail ; cliquer ou toucher le garde sélectionné, pour pouvoir
  // descendre jusqu'au bouton « Voir sur la carte » sans en sélectionner un autre au passage
  let garde = false;
  const viser = (evenement) => {
    const vise = proche(evenement);
    if (!vise) return;
    garde = evenement.type === "pointerdown";
    points.classed("vise", (d) => d === vise);
    detail.textContent = decrire(vise);
    $("afficher-point").hidden = false;
    $("afficher-point").onclick = () => afficherConstellation({ ...vise.parametres, ...optionsActuelles() });
  };
  $("afficher-point").hidden = true;
  svg.on("pointermove", (evenement) => { if (!garde) viser(evenement); }).on("pointerdown", viser);
}

/** Options du scénario en cours (navires mobiles, imprévus), gardées quand on change de constellation. */
const optionsActuelles = () => ({ navires_mobiles: etat.parametres.navires_mobiles, imprevus: etat.parametres.imprevus });

/** Tableau des quatre exemples, avec les conditions en cours. */
async function remplirTableauExemples() {
  const config = etat.config;
  const tableau = $("tableau-comparaison");
  const direct = etat.mode === "direct";
  const generation = etat.generation;
  tableau.innerHTML = `<thead><tr><th>Exemple</th><th>Coût</th>${config.exigences.map((e) =>
    `<th>${OBJECTIFS[e.metrique].titre}<br><small>${limiteLisible(e)}</small></th>`).join("")}</tr></thead><tbody></tbody>`;
  const corps = tableau.querySelector("tbody");

  for (const architecture of config.architectures) {
    const ligne = corps.insertRow();
    ligne.classList.toggle("courante", architecture.nom === exempleCorrespondant());
    ligne.insertCell().textContent = descriptionConstellation(architecture.parametres);
    const cout = ligne.insertCell();
    const cellules = config.exigences.map(() => Object.assign(ligne.insertCell(), { textContent: "…" }));
    const remplir = (statuts, estimations, cout_meur) => {
      cout.textContent = coutLisible(cout_meur);
      statuts.forEach((nom, i) => {
        const statut = STATUTS[nom];
        cellules[i].innerHTML = `<span class="${statut.classe}">${statut.symbole} ${valeurLisible(estimations[i], config.exigences[i])}</span>`;
      });
    };

    if (!direct) {
      const c = etat.synthese?.constellations.find((x) => x.nom === architecture.nom);
      if (c) remplir(c.resultats[nomVariante(etat.parametres)].statuts, c.resultats[nomVariante(etat.parametres)].estimations, c.cout_meur);
      continue;
    }
    // En direct : calcul par l'API, avec les mêmes options et le même nombre de semaines
    const parametres = {
      ...architecture.parametres, ...optionsActuelles(),
      n_tirages: etat.parametres.n_tirages, delai_acces_h: etat.parametres.delai_acces_h,
    };
    const cle = cleEssai(parametres);
    try {
      if (!etat.essais.has(cle)) etat.essais.set(cle, { parametres, simulation: await envoyerJson("api/simuler", parametres) });
      if (generation !== etat.generation) return;   // les réglages ont changé entre-temps
      const s = etat.essais.get(cle).simulation;
      remplir(s.verdicts.map((v) => v.statut), s.verdicts.map((v) => v.estimation), s.architecture.cout.total_meur);
    } catch (erreur) {
      cellules.forEach((c) => { c.textContent = "—"; });
      $("phrase-nuage").textContent = `Calcul des exemples impossible : ${erreur.message}`;
      return;
    }
  }
}

/** Branche les commandes des onglets de résultats, une fois au démarrage. */
function preparerResultats() {
  $("bilan-fixe").addEventListener("click", () => $("panneau-verdicts").scrollIntoView({ block: "start" }));
  $("choix-objectif").addEventListener("click", (evenement) => {
    const bouton = evenement.target.closest("button");
    if (!bouton) return;
    objectifMonteCarlo = bouton.dataset.id;
    afficherMonteCarlo();
    $("choix-objectif").querySelector(`[data-id="${objectifMonteCarlo}"]`).focus();   // les boutons ont été recréés
  });
  $("voir-reponse").addEventListener("click", () => {
    const [meilleure] = constellationsConformes();
    const parametres = { nombre_satellites: meilleure.nombre_plans * meilleure.satellites_par_plan, ...meilleure };
    $("reponse-defi").hidden = false;
    $("texte-reponse").textContent = `${descriptionConstellation(parametres)}, pour ${coutLisible(meilleure.cout_meur)}.`;
    $("afficher-reponse").onclick = () => afficherConstellation({
      nombre_satellites: parametres.nombre_satellites, nombre_plans: meilleure.nombre_plans,
      phasage: Math.min(1, meilleure.nombre_plans - 1), etalement_raan_deg: meilleure.etalement_raan_deg,
      altitude_km: meilleure.altitude_km,
    });
  });
}

/* ---------------------------------------------------------------------------
   Onglet Hypothèses
   --------------------------------------------------------------------------- */

/** Tableau du registre ; les hypothèses « à confirmer » sont mises en évidence. */
function afficherHypotheses() {
  const s = etat.config.scenario;
  $("scenario").textContent =
    `${s.description.split(".")[0]}. Chaque simulation dure ${nombreFr(s.duree_h / 24, 0)} jours, avec ${s.nombre_navires[0]} à ${s.nombre_navires[1]} navires.`;
  $("tableau-hypotheses").innerHTML =
    `<thead><tr><th>N°</th><th>Hypothèse</th><th>D'où elle vient</th><th>Statut</th></tr></thead><tbody>${
      etat.config.hypotheses.map((h) => `
        <tr class="${h.statut === "accepté" ? "" : "a-confirmer"}">
          <td>${h.id}</td><td>${h.enonce}</td><td>${h.source}</td><td>${h.statut}</td>
        </tr>`).join("")}</tbody>`;
}

"""Rapport de vérification : Markdown, CSV des tirages et figure.

Le rapport porte tout ce qu'il faut pour rejouer l'étude à l'identique :
graine, nombre de tirages, et une empreinte des fichiers de configuration.
Si un seul caractère d'une configuration change, l'empreinte change.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # rendu sans écran (serveur, intégration continue)
import matplotlib.pyplot as plt  # noqa: E402  (l'import doit suivre le choix du moteur de rendu)
import shapely  # noqa: E402

# empreinte_configuration vit dans empreinte.py ; réexportée ici pour cli.py et comparer.py
from .empreinte import empreinte_configuration  # noqa: E402,F401
from .monte_carlo import ResultatsMonteCarlo  # noqa: E402
from .scenario import Scenario  # noqa: E402
from .systeme import Systeme  # noqa: E402
from .verification import CONFORME, INDETERMINE, NON_CONFORME, Verdict  # noqa: E402


# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------
def nombre_fr(valeur: float, decimales: int = 2) -> str:
    """Formate un nombre à la française (virgule décimale)."""
    return f"{valeur:.{decimales}f}".replace(".", ",")


# ---------------------------------------------------------------------------
# Sorties
# ---------------------------------------------------------------------------
def ecrire_csv_tirages(resultats: ResultatsMonteCarlo, chemin: Path) -> None:
    """Écrit une ligne par tirage : de quoi refaire toutes les analyses dans un tableur."""
    colonnes = [
        "indice", "graine", "date_debut", "nombre_navires", "revisite_moyenne_h",
        "trou_max_p95_h", "temps_reponse_moyen_h", "taux_acces_delai", "succes_acces_delai",
    ]
    with chemin.open("w", newline="", encoding="utf-8") as fichier:
        ecrivain = csv.writer(fichier)
        ecrivain.writerow(colonnes)
        for t in resultats.tirages:
            ecrivain.writerow([
                t.indice, t.graine, t.date_debut.isoformat(), t.nombre_navires,
                f"{t.revisite_moyenne_h:.4f}", f"{t.trou_max_p95_h:.4f}",
                f"{t.temps_reponse_moyen_h:.4f}", f"{t.taux_acces_delai:.4f}", t.succes_acces_delai,
            ])


def tracer_figure(resultats: ResultatsMonteCarlo, scenario: Scenario, chemin: Path) -> None:
    """Carte des navires colorés par revisite moyenne + histogramme des trous maximaux."""
    figure, (axe_carte, axe_histo) = plt.subplots(1, 2, figsize=(12, 5))

    # --- Carte : chaque point est un navire d'un tirage ---
    nuage = axe_carte.scatter(
        resultats.lon_navires, resultats.lat_navires, c=resultats.revisite_navires_h,
        s=6, cmap="viridis", alpha=0.7,
    )
    for polygone in getattr(scenario.zone, "geoms", [scenario.zone]):  # contour de la zone
        x, y = shapely.get_exterior_ring(polygone).xy
        axe_carte.plot(x, y, color="black", linewidth=1)
    figure.colorbar(nuage, ax=axe_carte, label="Revisite moyenne (h)")
    axe_carte.set_xlabel("Longitude (°)")
    axe_carte.set_ylabel("Latitude (°)")
    axe_carte.set_title("Revisite moyenne par navire, tous tirages")
    axe_carte.set_aspect("equal")

    # --- Histogramme : distribution du trou de couverture maximal par navire ---
    axe_histo.hist(resultats.trou_max_navires_h, bins=40, color="#1D9E75", edgecolor="white")
    axe_histo.set_xlabel("Trou de couverture maximal (h)")
    axe_histo.set_ylabel("Nombre de navires")
    axe_histo.set_title("Trou maximal par navire, tous tirages")

    figure.tight_layout()
    figure.savefig(chemin, dpi=150)
    plt.close(figure)


def ecrire_rapport_markdown(
    chemin: Path,
    scenario: Scenario,
    systeme: Systeme,
    verdicts: list[Verdict],
    registre: dict[str, dict],
    anomalies: list[str],
    empreinte: str,
    noms_fichiers: dict[str, str],
) -> None:
    """Rédige le rapport de vérification au format Markdown."""
    compte = {s: sum(v.statut == s for v in verdicts) for s in (CONFORME, NON_CONFORME, INDETERMINE)}
    lignes: list[str] = []
    ajout = lignes.append

    # --- En-tête et traçabilité de l'étude ---
    ajout("# Rapport de vérification des exigences mission\n")
    ajout(f"- **Scénario** : {scenario.nom} (version {scenario.version})")
    ajout(f"- **Système évalué** : {systeme.nom} ({systeme.resume})")
    ajout(f"- **Monte Carlo** : {scenario.n_tirages} tirages, pas de {nombre_fr(scenario.pas_s, 0)} s, "
          f"fenêtre de {nombre_fr(scenario.duree_h, 0)} h")
    ajout(f"- **Options** : navires {'en mouvement' if scenario.navires_mobiles else 'immobiles'}, "
          f"imprévus {'simulés' if scenario.imprevus else 'non simulés'}")
    ajout(f"- **Graine** : {scenario.graine} · **Empreinte de configuration** : `{empreinte}`")
    ajout(f"- **Généré le** : {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC\n")

    # --- Synthèse ---
    ajout("## Synthèse\n")
    ajout(f"{compte[CONFORME]} exigence(s) conforme(s), {compte[NON_CONFORME]} non conforme(s), "
          f"{compte[INDETERMINE]} indéterminée(s).\n")

    # --- Tableau des verdicts ---
    ajout("## Verdicts\n")
    ajout("| Exigence | Libellé | Critère | Estimation | Intervalle | Marge | Méthode | Verdict |")
    ajout("|---|---|---|---|---|---|---|---|")
    for v in verdicts:
        e = v.exigence
        decimales = 3 if e.unite == "" else 2
        unite = f" {e.unite}" if e.unite else ""
        critere = f"{e.sens.replace('<=', '≤').replace('>=', '≥')} {nombre_fr(e.seuil, decimales)}{unite}"
        intervalle = (f"[{nombre_fr(v.borne_inf, decimales)} ; {nombre_fr(v.borne_sup, decimales)}] "
                      f"à {nombre_fr(e.confiance * 100, 0)} %")
        marge = f"{'+' if v.marge >= 0 else ''}{nombre_fr(v.marge, decimales)}"
        ajout(f"| {e.id} | {e.libelle} | {critere} | {nombre_fr(v.estimation, decimales)} | "
              f"{intervalle} | {marge} | {e.methode} | **{v.statut}** |")
    ajout("")
    ajout("Règle de décision : **conforme** si la borne défavorable de l'intervalle respecte le seuil ; "
          "**non conforme** si même la borne favorable le viole ; **indéterminé** sinon "
          "(augmenter le nombre de tirages ou modifier le système). Bornes unilatérales.\n")
    ajout("Clopper-Pearson suppose des essais indépendants. Les navires d'un même tirage partagent "
          "la même géométrie de constellation : l'intervalle obtenu est donc optimiste.\n")

    # --- Hypothèses ---
    ajout("## Hypothèses\n")
    ajout("| ID | Énoncé | Source | Statut |")
    ajout("|---|---|---|---|")
    for identifiant, h in registre.items():
        statut = f"**{h['statut']}**" if h["statut"] != "accepté" else h["statut"]
        ajout(f"| {identifiant} | {h['enonce']} | {h['source']} | {statut} |")
    ajout("")
    a_confirmer = [i for i, h in registre.items() if h["statut"] != "accepté"]
    if a_confirmer:
        ajout(f"Hypothèses à confirmer avec l'utilisateur ou les équipes : {', '.join(a_confirmer)}.\n")
    ajout("**Contrôle de traçabilité** : " + ("aucune anomalie." if not anomalies else ""))
    for anomalie in anomalies:
        ajout(f"- {anomalie}")
    ajout("")

    # --- Limites ---
    ajout("## Limites du modèle\n")
    if scenario.imprevus:
        ajout("- Détection simplifiée : probabilité fixe par passage (pas de bilan de liaison).")
    else:
        ajout("- Géométrie seule : un passage visible compte comme une détection (pas de bilan de liaison).")
    ajout("- Orbites circulaires, dérive J2 seule ; pas de traînée ni de maintien à poste.")
    ajout(f"- Navires {'aux trajets tirés au hasard' if scenario.navires_mobiles else 'immobiles'}, "
          "répartis uniformément au départ ; pas de densité de trafic réelle.")
    ajout("- Pas de segment sol : la latence de livraison n'est pas évaluée.")
    ajout("- Discrétisation temporelle : les accès plus courts que le pas de temps peuvent être manqués.\n")

    # --- Fichiers ---
    ajout("## Fichiers produits\n")
    for description, nom in noms_fichiers.items():
        ajout(f"- {description} : `{nom}`")
    ajout("")

    chemin.write_text("\n".join(lignes), encoding="utf-8")

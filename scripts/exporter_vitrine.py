"""Exporte la vitrine : une version du site qui fonctionne sans serveur de calcul.

Rôle : calculer à l'avance les résultats de toutes les constellations que les curseurs de la
page peuvent atteindre, les écrire en JSON, et les ranger à côté d'une copie de la page web.
Le dossier obtenu ne contient que des fichiers à lire : n'importe quel hébergeur de pages
statiques (GitHub Pages) peut le servir. Bouger un curseur ne lance aucun calcul : la page va
simplement lire le fichier de la constellation choisie.

Aucun calcul n'est écrit ici (règle de conception n° 1) : le script appelle les mêmes
fonctions que l'API, donc la vitrine et le site en direct affichent les mêmes résultats.

Usage, depuis la racine du dépôt :
    python scripts/exporter_vitrine.py                 # étude complète (200 tirages), dossier site/
    python scripts/exporter_vitrine.py --tirages 10    # essai rapide
    python -m http.server 8032 --directory site        # pour regarder le résultat en local

Dossier produit (les chemins sont ceux que lit web/app.js en mode vitrine) :
    site/                                           copie de la page (web/)
    site/donnees/configurations.json                scénario, exigences, hypothèses, grille des curseurs
    site/donnees/synthese.json                      coût et verdicts de toutes les constellations
    site/donnees/traces/<altitude>.json             trajectoire de référence, commune à une altitude
    site/donnees/constellations/<nom>/<variante>.json   simulation et animation
"""

from __future__ import annotations

import os

# Un seul fil d'exécution par processus pour l'algèbre linéaire : les calculs sont déjà répartis
# entre plusieurs processus. À régler avant le chargement de numpy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

from simu_mission.api import (  # noqa: E402
    BORNES,
    DOSSIER_WEB,
    ParametresAnimation,
    ParametresSimulation,
    calculer_donnees_animation,
    calculer_simulation,
    configurations,
    contexte,
)

# Dossier de sortie par défaut : site/ à la racine du dépôt (ignoré par git, car reproductible)
DOSSIER_SITE = Path(__file__).resolve().parents[1] / "site"

# Positions des curseurs de la vitrine. Toutes les combinaisons sont calculées : ajouter une
# valeur multiplie le temps d'export et la taille du site. Les quatre architectures d'exemple
# (config/systeme_*.yaml) doivent en faire partie : un test le vérifie.
GRILLE = {
    "etalement_raan_deg": [180, 360],
    "nombre_plans": [1, 2, 3, 4, 5, 6],
    "satellites_par_plan": [1, 2, 3, 4],
    "altitude_km": [400, 520, 700, 900],
}

# Options du scénario, calculées pour chaque constellation : nom du fichier → réglages
VARIANTES = {
    "fixes": {"navires_mobiles": False, "imprevus": False},
    "mobiles": {"navires_mobiles": True, "imprevus": False},
    "fixes_imprevus": {"navires_mobiles": False, "imprevus": True},
    "mobiles_imprevus": {"navires_mobiles": True, "imprevus": True},
}

# Au-delà de 8 calculs en parallèle, les processus se disputent la mémoire et tout ralentit
PROCESSUS_MAX = 8


def ecrire_json(chemin: Path, donnees: dict) -> None:
    """Écrit un document JSON compact, en créant son dossier si besoin.

    allow_nan=False : une valeur NaN provoque une erreur ici, plutôt qu'un fichier
    que le navigateur ne saurait pas relire.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(donnees, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    chemin.write_text(texte, encoding="utf-8")


def architectures_de_la_grille(grille: dict) -> list[dict]:
    """Paramètres de chaque constellation de la grille.

    Avec un seul plan, étoile et delta désignent la même constellation : seule l'étoile est gardée.
    Le décalage entre plans voisins (phasage) vaut 1 dès qu'il y a au moins deux plans.
    """
    return [
        {
            "nombre_satellites": plans * par_plan, "nombre_plans": plans, "phasage": min(1, plans - 1),
            "etalement_raan_deg": motif, "altitude_km": altitude,
        }
        for motif in grille["etalement_raan_deg"]
        for plans in grille["nombre_plans"]
        for par_plan in grille["satellites_par_plan"]
        for altitude in grille["altitude_km"]
        if plans > 1 or motif == 180
    ]


def exporter_constellation(dossier: Path, architecture: dict, n_tirages: int) -> dict:
    """Calcule et écrit les variantes d'une constellation ; retourne sa ligne de synthèse.

    Fonction indépendante des autres constellations : elle peut tourner dans son propre
    processus. Chaque tirage a sa graine, donc l'ordre des calculs ne change rien.
    """
    resultats = {}
    for variante, options in VARIANTES.items():
        simulation = calculer_simulation(ParametresSimulation(
            **architecture, **options, n_tirages=n_tirages, delai_acces_h=contexte()["scenario"].delai_acces_h
        ))
        # La durée du calcul ne décrit que la machine d'export : sans elle, deux exports de la même
        # configuration donnent des fichiers identiques. Les autres colonnes ne sont pas affichées.
        del simulation["duree_calcul_s"], simulation["tirages"]["graine"], simulation["tirages"]["date_debut"]

        animation = calculer_donnees_animation(ParametresAnimation(**architecture, **options))
        del animation["trace"]   # commune à toutes les constellations de même altitude : écrite à part

        nom = simulation["architecture"]["nom"]
        ecrire_json(
            dossier / "donnees" / "constellations" / nom / f"{variante}.json",
            {"simulation": simulation, "animation": animation},
        )
        resultats[variante] = {
            "statuts": [v["statut"] for v in simulation["verdicts"]],
            "estimations": [round(v["estimation"], 4) for v in simulation["verdicts"]],
        }
    return {
        "nom": nom,
        "etalement_raan_deg": architecture["etalement_raan_deg"],
        "nombre_plans": architecture["nombre_plans"],
        "satellites_par_plan": architecture["nombre_satellites"] // architecture["nombre_plans"],
        "altitude_km": architecture["altitude_km"],
        "cout_meur": simulation["architecture"]["cout"]["total_meur"],
        "resultats": resultats,
    }


def exporter(dossier: Path, n_tirages: int | None = None, grille: dict | None = None) -> list[str]:
    """Produit la vitrine complète dans un dossier.

    Les fichiers déjà présents sont remplacés ; les données d'un export précédent sont supprimées.

    Paramètres
    ----------
    dossier : dossier de sortie, créé s'il n'existe pas
    n_tirages : nombre de tirages Monte Carlo (None = celui du scénario, comme les rapports)
    grille : positions des curseurs (None = GRILLE)

    Retourne
    --------
    Noms des constellations exportées.
    """
    grille = GRILLE if grille is None else grille
    n_tirages = contexte()["scenario"].n_tirages if n_tirages is None else n_tirages
    architectures = architectures_de_la_grille(grille)

    # 1) La page web, copiée telle quelle : c'est elle qui détecte l'absence d'API
    shutil.rmtree(dossier / "donnees", ignore_errors=True)
    shutil.copytree(DOSSIER_WEB, dossier, dirs_exist_ok=True)

    # 2) Ce que la page lit au démarrage, plus les positions des curseurs
    ecrire_json(dossier / "donnees" / "configurations.json", {**configurations(), "grille": grille})

    # 3) Une trajectoire de référence par altitude (voir animation.py)
    for altitude_km in grille["altitude_km"]:
        animation = calculer_donnees_animation(ParametresAnimation(
            nombre_satellites=1, nombre_plans=1, phasage=0, altitude_km=altitude_km
        ))
        ecrire_json(dossier / "donnees" / "traces" / f"{altitude_km}.json", animation["trace"])

    # 4) Les résultats de chaque constellation, calculés en parallèle, en laissant un cœur libre
    processus = max(1, min(len(architectures), PROCESSUS_MAX, (os.cpu_count() or 2) - 1))
    if os.environ.get("CI"):   # machine dédiée à cette tâche : inutile de garder un cœur libre
        processus = max(1, min(PROCESSUS_MAX, os.cpu_count() or 1))
    print(f"{len(architectures)} constellations × {len(VARIANTES)} variantes, {n_tirages} tirages chacune, "
          f"{processus} calculs en parallèle…", flush=True)
    synthese = []
    with ProcessPoolExecutor(max_workers=processus) as executeur:
        taches = [executeur.submit(exporter_constellation, dossier, a, n_tirages) for a in architectures]
        for rang, tache in enumerate(taches, start=1):
            synthese.append(tache.result())   # result() relaie aussi les erreurs
            if rang % 20 == 0 or rang == len(taches):
                print(f"  {rang}/{len(taches)} constellations terminées", flush=True)

    # 5) La synthèse, pour l'onglet Comparaison et le défi « la moins chère »
    ecrire_json(dossier / "donnees" / "synthese.json", {"n_tirages": n_tirages, "constellations": synthese})
    return [ligne["nom"] for ligne in synthese]


def main() -> None:
    """Lit les options de la ligne de commande et lance l'export."""
    minimum, maximum = BORNES["n_tirages"]
    analyseur = argparse.ArgumentParser(description="Exporte la vitrine statique du simulateur.")
    analyseur.add_argument("--sortie", type=Path, default=DOSSIER_SITE, help="dossier de sortie (site/ par défaut)")
    analyseur.add_argument("--tirages", type=int, default=None,
                           help=f"nombre de tirages, de {minimum} à {maximum} (celui du scénario par défaut)")
    options = analyseur.parse_args()
    if options.tirages is not None and not minimum <= options.tirages <= maximum:
        analyseur.error(f"--tirages doit être compris entre {minimum} et {maximum}")

    noms = exporter(options.sortie, options.tirages)
    taille_mo = sum(f.stat().st_size for f in options.sortie.rglob("*") if f.is_file()) / 1024**2
    print(f"Vitrine écrite dans {options.sortie} : {len(noms)} constellations, {taille_mo:.0f} Mo.")


if __name__ == "__main__":
    main()

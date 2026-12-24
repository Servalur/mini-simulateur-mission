"""Exporte la vitrine : une version du site qui fonctionne sans serveur de calcul.

Rôle : calculer à l'avance les résultats des architectures d'exemple, les écrire en JSON,
et les ranger à côté d'une copie de la page web. Le dossier obtenu ne contient que des
fichiers à lire : n'importe quel hébergeur de pages statiques (GitHub Pages) peut le servir.

Aucun calcul n'est écrit ici (règle de conception n° 1) : le script appelle les mêmes
fonctions que l'API, donc la vitrine et le site en direct affichent les mêmes résultats.

Usage, depuis la racine du dépôt :
    python scripts/exporter_vitrine.py                 # étude complète (200 tirages), dossier site/
    python scripts/exporter_vitrine.py --tirages 20    # essai rapide
    python -m http.server 8032 --directory site        # pour regarder le résultat en local

Dossier produit (les chemins sont ceux que lit web/app.js en mode vitrine) :
    site/index.html, app.js, style.css
    site/donnees/configurations.json
    site/donnees/architectures/<nom>/simuler.json
    site/donnees/architectures/<nom>/animation.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from simu_mission.api import (
    BORNES,
    DOSSIER_WEB,
    ParametresSimulation,
    calculer_donnees_animation,
    calculer_simulation,
    configurations,
    contexte,
)

# Dossier de sortie par défaut : site/ à la racine du dépôt (ignoré par git, car reproductible)
DOSSIER_SITE = Path(__file__).resolve().parents[1] / "site"


def ecrire_json(chemin: Path, donnees: dict) -> None:
    """Écrit un document JSON compact, en créant son dossier si besoin.

    allow_nan=False : une valeur NaN provoque une erreur ici, plutôt qu'un fichier
    que le navigateur ne saurait pas relire.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(donnees, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    chemin.write_text(texte, encoding="utf-8")


def exporter_architecture(dossier: Path, nom: str, n_tirages: int) -> str:
    """Calcule et écrit les deux fichiers d'une architecture d'exemple ; retourne son nom.

    Fonction indépendante des autres architectures : elle peut tourner dans son propre
    processus. Chaque tirage a sa graine, donc l'ordre des calculs ne change rien.
    """
    ctx = contexte()
    architecture = ctx["architectures"][nom]
    parametres = ParametresSimulation(
        **architecture.model_dump(), n_tirages=n_tirages, delai_acces_h=ctx["scenario"].delai_acces_h
    )
    simulation = calculer_simulation(parametres)
    # La durée du calcul change à chaque exécution et ne décrit que la machine d'export :
    # sans elle, deux exports de la même configuration donnent des fichiers identiques.
    del simulation["duree_calcul_s"]

    dossier_architecture = dossier / "donnees" / "architectures" / nom
    ecrire_json(dossier_architecture / "simuler.json", simulation)
    ecrire_json(dossier_architecture / "animation.json", calculer_donnees_animation(architecture))
    return nom


def exporter(dossier: Path, n_tirages: int | None = None) -> list[str]:
    """Produit la vitrine complète dans un dossier.

    Les fichiers déjà présents sont remplacés ; rien d'autre n'est supprimé.

    Paramètres
    ----------
    dossier : dossier de sortie, créé s'il n'existe pas
    n_tirages : nombre de tirages Monte Carlo (None = celui du scénario, comme les rapports)

    Retourne
    --------
    Noms des architectures exportées.
    """
    ctx = contexte()
    noms = list(ctx["architectures"])
    n_tirages = ctx["scenario"].n_tirages if n_tirages is None else n_tirages

    # 1) La page web, copiée telle quelle : c'est elle qui détecte l'absence d'API
    shutil.copytree(DOSSIER_WEB, dossier, dirs_exist_ok=True)

    # 2) Ce que la page lit au démarrage : scénario, architectures, exigences, hypothèses
    ecrire_json(dossier / "donnees" / "configurations.json", configurations())

    # 3) Les résultats de chaque architecture, calculés en parallèle : un processus par
    #    architecture, en laissant un cœur libre pour ne pas bloquer la machine
    processus = max(1, min(len(noms), (os.cpu_count() or 2) - 1))
    print(f"{len(noms)} architectures, {n_tirages} tirages chacune, {processus} calculs en parallèle…", flush=True)
    with ProcessPoolExecutor(max_workers=processus) as executeur:
        taches = [executeur.submit(exporter_architecture, dossier, nom, n_tirages) for nom in noms]
        for tache in taches:
            print(f"  {tache.result()} : terminé", flush=True)   # result() relaie aussi les erreurs

    return noms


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
    taille_ko = sum(f.stat().st_size for f in options.sortie.rglob("*") if f.is_file()) / 1024
    print(f"Vitrine écrite dans {options.sortie} : {len(noms)} architectures, {taille_ko:.0f} Ko.")


if __name__ == "__main__":
    main()

"""Étude de compromis : plusieurs architectures face au même besoin et aux mêmes exigences.

Exemple :
    python -m simu_mission.comparer \
        --scenario config/scenario_peche_illegale.yaml \
        --exigences config/exigences.yaml \
        --hypotheses config/hypotheses.yaml \
        --systemes config/systeme_walker_6_3_1.yaml config/systeme_walker_12_3_1.yaml \
                   config/systeme_walker_12_4_1.yaml config/systeme_etoile_12_4.yaml \
        --sortie resultats/comparaison

Point de méthode : toutes les architectures sont évaluées avec la MÊME graine, donc
les mêmes dates de début et les mêmes navires (« nombres aléatoires communs »).
Les écarts observés viennent de l'architecture, pas du hasard des tirages.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .cli import ajouter_options_communes, charger_scenario_avec_options, executer_etude, fichiers_de_configuration
from .rapport import nombre_fr
from .registre import charger_registre
from .systeme import charger_systeme
from .verification import CONFORME, NON_CONFORME, charger_exigences

# Pictogrammes texte pour un tableau lisible d'un coup d'œil
SYMBOLES = {CONFORME: "✅", NON_CONFORME: "❌"}


def main(arguments: list[str] | None = None) -> int:
    """Évalue chaque architecture puis écrit un tableau de comparaison."""
    parseur = argparse.ArgumentParser(prog="simu-mission-comparer", description=__doc__.splitlines()[0])
    ajouter_options_communes(parseur)
    parseur.add_argument("--systemes", type=Path, nargs="+", required=True, help="Fichiers système à comparer")
    parseur.add_argument("--sortie", type=Path, default=Path("resultats/comparaison"), help="Dossier des résultats")
    args = parseur.parse_args(arguments)

    scenario = charger_scenario_avec_options(args)
    exigences = charger_exigences(args.exigences)
    registre = charger_registre(args.hypotheses)

    # --- Une étude complète par architecture, chacune dans son sous-dossier ---
    lignes_resultats = []
    for chemin_systeme in args.systemes:
        systeme = charger_systeme(chemin_systeme)
        verdicts = executer_etude(
            scenario, systeme, exigences, registre,
            fichiers_de_configuration(args.scenario, [chemin_systeme, args.exigences, args.hypotheses]),
            args.sortie / systeme.nom,
        )
        lignes_resultats.append((systeme, verdicts))

    # --- Tableau de comparaison : une ligne par architecture, une colonne par exigence ---
    entete = "| Architecture | " + " | ".join(f"{e.id} ({e.sens.replace('<=', '≤').replace('>=', '≥')} "
                                              f"{nombre_fr(e.seuil, 2)}{' ' + e.unite if e.unite else ''})"
                                              for e in exigences) + " |"
    lignes = [
        "# Comparaison d'architectures\n",
        f"Scénario : {scenario.nom} · {scenario.n_tirages} tirages · graine {scenario.graine} "
        "(mêmes tirages pour toutes les architectures)\n",
        entete,
        "|---" * (len(exigences) + 1) + "|",
    ]
    for systeme, verdicts in lignes_resultats:
        cellules = [
            f"{SYMBOLES.get(v.statut, '❔')} {nombre_fr(v.estimation, 3 if v.exigence.unite == '' else 2)}"
            for v in verdicts
        ]
        lignes.append(f"| {systeme.resume} | " + " | ".join(cellules) + " |")
    lignes.append("\n✅ conforme · ❌ non conforme · ❔ indéterminé. Détail dans le sous-dossier de chaque architecture.\n")

    args.sortie.mkdir(parents=True, exist_ok=True)
    chemin = args.sortie / "comparaison.md"
    chemin.write_text("\n".join(lignes), encoding="utf-8")
    print(f"Comparaison écrite dans {chemin}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

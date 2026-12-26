"""Point d'entrée en ligne de commande : évaluation d'UNE architecture.

Exemple :
    python -m simu_mission \
        --scenario config/scenario_peche_illegale.yaml \
        --systeme config/systeme_etoile_12_4.yaml \
        --exigences config/exigences.yaml \
        --hypotheses config/hypotheses.yaml \
        --sortie resultats/etoile_12_4

Pour comparer plusieurs architectures, voir comparer.py.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from .rapport import ecrire_csv_tirages, ecrire_rapport_markdown, empreinte_configuration, tracer_figure
from .registre import charger_registre, verifier_tracabilite
from .scenario import Scenario, adapter_scenario, charger_scenario
from .systeme import Systeme, charger_systeme
from .verification import Exigence, Verdict, charger_exigences, verifier_architecture

# Noms des fichiers produits dans le dossier de sortie
NOMS_SORTIES = {
    "Rapport": "rapport_verification.md",
    "Métriques par tirage": "tirages.csv",
    "Figure": "figure_revisite.png",
}


def fichiers_de_configuration(chemin_scenario: Path, autres: list[Path]) -> list[Path]:
    """Liste des fichiers qui définissent l'étude (pour l'empreinte de reproductibilité)."""
    fichiers = [chemin_scenario, *autres]
    dossier_zones = chemin_scenario.parent / "zones"
    if dossier_zones.exists():
        fichiers += sorted(dossier_zones.glob("*.geojson"))
    return fichiers


def executer_etude(
    scenario: Scenario,
    systeme: Systeme,
    exigences: list[Exigence],
    registre: dict[str, dict],
    fichiers_config: list[Path],
    dossier_sortie: Path,
) -> list[Verdict]:
    """Simule une architecture, vérifie les exigences et écrit le rapport. Retourne les verdicts."""
    # --- Contrôle de traçabilité des hypothèses ---
    references = {"Le scénario": scenario.hypotheses, "Le système": systeme.hypotheses}
    for e in exigences:
        references[f"L'exigence {e.id}"] = list(e.hypotheses)
    anomalies = verifier_tracabilite(references, registre)

    # --- Simulation Monte Carlo ---
    print(f"Simulation : {scenario.n_tirages} tirages, {len(systeme.orbites)} satellites ({systeme.resume})")
    debut = time.perf_counter()
    # Simulation puis vérification des exigences : même fonction que l'interface web
    resultats, verdicts = verifier_architecture(scenario, systeme, exigences, afficher_progression=True)
    print(f"Simulation terminée en {time.perf_counter() - debut:.1f} s")

    # --- Sorties ---
    dossier_sortie.mkdir(parents=True, exist_ok=True)
    ecrire_csv_tirages(resultats, dossier_sortie / NOMS_SORTIES["Métriques par tirage"])
    tracer_figure(resultats, scenario, dossier_sortie / NOMS_SORTIES["Figure"])
    ecrire_rapport_markdown(
        dossier_sortie / NOMS_SORTIES["Rapport"], scenario, systeme, verdicts, registre, anomalies,
        empreinte_configuration(fichiers_config), NOMS_SORTIES,
    )

    for v in verdicts:
        print(f"  {v.exigence.id:8s} {v.statut:13s} estimation {v.estimation:.3f}  "
              f"[{v.borne_inf:.3f} ; {v.borne_sup:.3f}]")
    return verdicts


def ajouter_options_communes(parseur: argparse.ArgumentParser) -> None:
    """Options partagées par l'évaluation simple et la comparaison."""
    parseur.add_argument("--scenario", type=Path, required=True, help="Fichier scénario YAML (le besoin)")
    parseur.add_argument("--exigences", type=Path, required=True, help="Fichier d'exigences YAML")
    parseur.add_argument("--hypotheses", type=Path, required=True, help="Registre des hypothèses YAML")
    parseur.add_argument("--tirages", type=int, default=None, help="Remplace le nombre de tirages du scénario")
    parseur.add_argument("--graine", type=int, default=None, help="Remplace la graine du scénario")
    # Sans l'option, la valeur du fichier scénario est gardée (None)
    parseur.add_argument("--navires-mobiles", action="store_true", default=None, help="Fait bouger les navires")
    parseur.add_argument("--imprevus", action="store_true", default=None,
                         help="Simule les pannes de satellites et les passages ratés")


def charger_scenario_avec_options(args: argparse.Namespace) -> Scenario:
    """Charge le scénario et applique les éventuels remplacements de la ligne de commande."""
    # adapter_scenario garde la valeur du fichier quand l'option vaut None
    return adapter_scenario(
        charger_scenario(args.scenario), n_tirages=args.tirages, graine=args.graine,
        navires_mobiles=args.navires_mobiles, imprevus=args.imprevus,
    )


def main(arguments: list[str] | None = None) -> int:
    """Évalue une architecture face au scénario et aux exigences. Retourne le code de sortie."""
    parseur = argparse.ArgumentParser(
        prog="simu-mission",
        description="Mini simulateur de performance mission : revisite, Monte Carlo et vérification des exigences.",
    )
    ajouter_options_communes(parseur)
    parseur.add_argument("--systeme", type=Path, required=True, help="Fichier système YAML (la solution)")
    parseur.add_argument("--sortie", type=Path, default=Path("resultats"), help="Dossier des résultats")
    args = parseur.parse_args(arguments)

    scenario = charger_scenario_avec_options(args)
    executer_etude(
        scenario,
        charger_systeme(args.systeme),
        charger_exigences(args.exigences),
        charger_registre(args.hypotheses),
        fichiers_de_configuration(args.scenario, [args.systeme, args.exigences, args.hypotheses]),
        args.sortie,
    )
    print(f"Rapport écrit dans {args.sortie / NOMS_SORTIES['Rapport']}")
    return 0

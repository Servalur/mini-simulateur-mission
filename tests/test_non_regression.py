"""Test de non-régression : les premiers tirages redonnent les résultats d'exemple publiés.

Principe : chaque tirage a sa propre graine, dérivée de la graine maîtresse par
SeedSequence. Les graines des 3 premiers tirages sont les mêmes que l'étude compte
3 ou 200 tirages. On peut donc rejouer rapidement le début de l'étude publiée dans
exemples/comparaison et comparer ligne à ligne avec le fichier tirages.csv.

Si ce test échoue après une modification, c'est qu'elle a changé les résultats :
à justifier (et régénérer les exemples), ou à corriger.
"""

import csv
from dataclasses import replace
from pathlib import Path

import pytest

from simu_mission import monte_carlo
from simu_mission.scenario import charger_scenario
from simu_mission.systeme import charger_systeme

RACINE = Path(__file__).resolve().parents[1]
CONFIG = RACINE / "config"
EXEMPLES = RACINE / "exemples" / "comparaison"

# Nombre de tirages rejoués : assez pour couvrir plusieurs dates et nombres de navires,
# assez peu pour que le test reste rapide (quelques secondes)
TIRAGES_REJOUES = 3

# Colonnes du CSV comparées aux résultats recalculés (arrondies à 4 décimales dans le fichier)
COLONNES_METRIQUES = ["revisite_moyenne_h", "trou_max_p95_h", "temps_reponse_moyen_h", "taux_acces_delai"]


def lire_csv(chemin: Path) -> list[dict[str, str]]:
    """Lit un fichier tirages.csv et renvoie ses lignes sous forme de dictionnaires."""
    with chemin.open(encoding="utf-8") as fichier:
        return list(csv.DictReader(fichier))


@pytest.mark.parametrize("fichier_systeme", ["systeme_etoile_12_4.yaml", "systeme_walker_12_4_1.yaml"])
def test_premiers_tirages_identiques_aux_exemples(fichier_systeme):
    # Scénario d'exemple, réduit aux premiers tirages
    scenario = replace(charger_scenario(CONFIG / "scenario_peche_illegale.yaml"), n_tirages=TIRAGES_REJOUES)
    systeme = charger_systeme(CONFIG / fichier_systeme)

    resultats = monte_carlo.executer(scenario, systeme, afficher_progression=False)
    reference = lire_csv(EXEMPLES / systeme.nom / "tirages.csv")[:TIRAGES_REJOUES]

    for tirage, ligne in zip(resultats.tirages, reference):
        # Mêmes conditions tirées au hasard : graine, date de début, nombre de navires
        assert tirage.graine == int(ligne["graine"])
        assert tirage.date_debut.isoformat() == ligne["date_debut"]
        assert tirage.nombre_navires == int(ligne["nombre_navires"])
        assert tirage.succes_acces_delai == int(ligne["succes_acces_delai"])
        # Mêmes métriques, à l'arrondi du fichier près (4 décimales)
        for colonne in COLONNES_METRIQUES:
            assert getattr(tirage, colonne) == pytest.approx(float(ligne[colonne]), abs=1e-4)

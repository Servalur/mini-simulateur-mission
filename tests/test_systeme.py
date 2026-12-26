"""Tests de la construction du système et de l'adaptation du scénario.

On vérifie que décrire une architecture par un dictionnaire (interface web) ou par
un fichier YAML (ligne de commande) donne exactement le même système, et que les
remplacements de paramètres sont contrôlés comme au chargement du fichier.
"""

from pathlib import Path

import numpy as np
import pytest
import yaml

from simu_mission.scenario import adapter_scenario, charger_scenario
from simu_mission.systeme import charger_systeme, construire_systeme

RACINE = Path(__file__).resolve().parents[1]
CONFIG = RACINE / "config"


def parametres_etoile() -> dict:
    """Dictionnaire équivalent au fichier systeme_etoile_12_4.yaml."""
    return {
        "nom": "etoile_12_4_520km",
        "constellation": {
            "type": "walker", "altitude_km": 520, "inclinaison_deg": "heliosynchrone",
            "nombre_satellites": 12, "nombre_plans": 4, "phasage": 1,
            "etalement_raan_deg": 180, "raan_origine_deg": 0,
        },
        "capteur": {"masque_elevation_deg": 10, "demi_angle_champ_deg": 50},
        "hypotheses": ["H-001", "H-002", "H-003", "H-016"],
    }


def test_dictionnaire_et_fichier_donnent_le_meme_systeme():
    depuis_fichier = charger_systeme(CONFIG / "systeme_etoile_12_4.yaml")
    depuis_dictionnaire = construire_systeme(parametres_etoile())
    # Les dataclasses se comparent champ par champ : orbites, capteur, résumé, hypothèses
    assert depuis_dictionnaire == depuis_fichier


def test_tous_les_fichiers_systeme_passent_par_construire_systeme():
    for chemin in sorted(CONFIG.glob("systeme_*.yaml")):
        donnees = yaml.safe_load(chemin.read_text(encoding="utf-8"))
        assert construire_systeme(donnees) == charger_systeme(chemin)


def test_inclinaison_numerique():
    parametres = parametres_etoile()
    parametres["constellation"]["inclinaison_deg"] = 53.0
    systeme = construire_systeme(parametres)
    assert systeme.orbites[0].inclinaison_rad == pytest.approx(np.radians(53.0))
    assert "i = 53,00°" in systeme.resume


@pytest.mark.parametrize(
    "champ, valeur",
    [("nombre_satellites", 10), ("phasage", 4), ("phasage", -1), ("type", "flower")],
)
def test_constellation_incoherente_refusee(champ, valeur):
    # 10 satellites sur 4 plans, phasage hors de [0, 4[, type inconnu : tout doit être refusé
    parametres = parametres_etoile()
    parametres["constellation"][champ] = valeur
    with pytest.raises(ValueError):
        construire_systeme(parametres)


def test_adapter_scenario_remplace_seulement_ce_qui_est_donne():
    scenario = charger_scenario(CONFIG / "scenario_peche_illegale.yaml")
    adapte = adapter_scenario(scenario, n_tirages=20, delai_acces_h=2.0)
    assert adapte.n_tirages == 20
    assert adapte.delai_acces_h == 2.0
    assert adapte.graine == scenario.graine          # non fourni : valeur du fichier gardée
    assert scenario.n_tirages == 200                 # l'original n'est pas modifié


@pytest.mark.parametrize("remplacements", [{"n_tirages": 1}, {"delai_acces_h": 0.0}, {"delai_acces_h": 168.0}])
def test_adapter_scenario_refuse_les_valeurs_incoherentes(remplacements):
    scenario = charger_scenario(CONFIG / "scenario_peche_illegale.yaml")
    with pytest.raises(ValueError):
        adapter_scenario(scenario, **remplacements)

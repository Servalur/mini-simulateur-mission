"""Tests des imprévus : pannes de satellites et passages ratés."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from simu_mission.imprevus import Imprevus
from simu_mission.monte_carlo import executer
from simu_mission.scenario import adapter_scenario, charger_scenario
from simu_mission.systeme import charger_systeme

CONFIG = Path(__file__).resolve().parents[1] / "config"
SCENARIO = adapter_scenario(charger_scenario(CONFIG / "scenario_peche_illegale.yaml"), n_tirages=2)
SYSTEME = charger_systeme(CONFIG / "systeme_etoile_12_4.yaml")


def imprevus(panne: float = 0.0, detection: float = 1.0, satellites: int = 1) -> Imprevus:
    """Imprévus de test, avec une graine fixe."""
    return Imprevus(np.random.default_rng(3), satellites, panne, detection)


def test_frequence_des_pannes():
    """Sur 100 000 satellites, 5 % de risque donne environ 5 % de pannes (écart-type : 0,07 point)."""
    assert imprevus(panne=0.05, satellites=100_000).en_panne.mean() == pytest.approx(0.05, abs=0.003)


def test_un_passage_est_rate_en_entier():
    """Le sort est tiré une fois par passage : un navire est repéré tout du long, ou pas du tout."""
    vu = np.ones((10, 2000), dtype=bool)             # un seul passage de 10 instants, 2 000 navires
    repere = imprevus(detection=0.9).retirer_passages_rates(vu, np.arange(10))
    assert (repere == repere[0]).all()
    assert repere[0].mean() == pytest.approx(0.9, abs=0.03)


def test_deux_passages_sont_independants():
    """Un saut dans les instants sépare deux passages : l'un peut être raté et l'autre non."""
    vu = np.ones((8, 2000), dtype=bool)
    instants = np.array([0, 1, 2, 3, 100, 101, 102, 103])
    repere = imprevus(detection=0.5).retirer_passages_rates(vu, instants)
    premier, second = repere[0], repere[4]
    assert (repere[:4] == premier).all() and (repere[4:] == second).all()
    # Indépendants : un quart des navires dans chacun des quatre cas
    assert (premier & second).mean() == pytest.approx(0.25, abs=0.04)


def test_aucun_navire_invente():
    """Un imprévu ne peut que retirer des accès, jamais en ajouter."""
    vu = np.random.default_rng(1).random((50, 30)) < 0.5
    repere = imprevus(detection=0.7).retirer_passages_rates(vu, np.arange(50))
    assert not (repere & ~vu).any()


def test_sans_risque_resultats_inchanges():
    """Aucune panne et détection certaine : l'option activée redonne exactement les mêmes résultats."""
    sans_risque = replace(SCENARIO, imprevus=True, probabilite_panne_satellite=0.0, probabilite_detection_passage=1.0)
    assert (executer(sans_risque, SYSTEME, afficher_progression=False).tirages
            == executer(SCENARIO, SYSTEME, afficher_progression=False).tirages)


def test_imprevus_degradent_la_couverture():
    """Avec les probabilités du scénario, les mêmes semaines ont des trous plus longs."""
    avec = executer(replace(SCENARIO, imprevus=True), SYSTEME, afficher_progression=False).tirages
    sans = executer(SCENARIO, SYSTEME, afficher_progression=False).tirages
    for a, s in zip(avec, sans):
        assert a.date_debut == s.date_debut and a.nombre_navires == s.nombre_navires
        assert a.trou_max_p95_h > s.trou_max_p95_h

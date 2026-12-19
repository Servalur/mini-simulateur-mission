"""Tests des intervalles de confiance et de la règle de décision."""

import numpy as np
import pytest

from simu_mission.statistiques import bornes_bootstrap, bornes_clopper_pearson
from simu_mission.verification import CONFORME, INDETERMINE, NON_CONFORME, decider


def test_clopper_pearson_tous_succes():
    """10 succès sur 10 : borne basse à 95 % = 0,05^(1/10) ≈ 0,741 (formule fermée)."""
    inf, sup = bornes_clopper_pearson(10, 10, 0.95)
    assert inf == pytest.approx(0.05 ** (1 / 10), rel=1e-6)
    assert sup == 1.0


def test_clopper_pearson_aucun_succes():
    """0 succès sur 10 : borne haute à 95 % = 1 − 0,05^(1/10) ≈ 0,259."""
    inf, sup = bornes_clopper_pearson(0, 10, 0.95)
    assert inf == 0.0
    assert sup == pytest.approx(1 - 0.05 ** (1 / 10), rel=1e-6)


def test_bootstrap_encadre_la_moyenne():
    valeurs = np.random.default_rng(0).normal(5.0, 1.0, size=200)
    estimation, inf, sup = bornes_bootstrap(valeurs, 0.95, rng=np.random.default_rng(1))
    assert inf < estimation < sup
    assert estimation == pytest.approx(valeurs.mean())


@pytest.mark.parametrize(
    "sens, seuil, inf, sup, attendu",
    [
        ("<=", 6.0, 4.0, 5.0, CONFORME),       # tout l'intervalle sous le seuil
        ("<=", 6.0, 7.0, 8.0, NON_CONFORME),   # tout l'intervalle au-dessus
        ("<=", 6.0, 5.5, 6.5, INDETERMINE),    # le seuil coupe l'intervalle
        (">=", 0.9, 0.92, 0.95, CONFORME),
        (">=", 0.9, 0.80, 0.85, NON_CONFORME),
        (">=", 0.9, 0.88, 0.93, INDETERMINE),
    ],
)
def test_regle_de_decision(sens, seuil, inf, sup, attendu):
    statut, _ = decider(sens, seuil, inf, sup)
    assert statut == attendu


def test_marge_mesuree_depuis_la_borne_defavorable():
    _, marge = decider("<=", 6.0, 4.0, 5.0)
    assert marge == pytest.approx(1.0)    # 6,0 − borne haute 5,0
    _, marge = decider(">=", 0.9, 0.92, 0.95)
    assert marge == pytest.approx(0.02)   # borne basse 0,92 − 0,90

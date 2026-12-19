"""Tests des métriques de revisite sur une série construite à la main."""

import numpy as np
import pytest

from simu_mission.revisite import acces_dans_delai, extraire_acces, metriques_point

# Série de 10 pas d'une heure : accès aux pas 2-3 et 7
SERIE = np.array([0, 0, 1, 1, 0, 0, 0, 1, 0, 0], dtype=bool)


def test_extraire_acces():
    debuts, fins = extraire_acces(SERIE)
    assert debuts.tolist() == [2, 7]
    assert fins.tolist() == [4, 8]


def test_metriques_calculees_a_la_main():
    m = metriques_point(SERIE, pas_s=3600)
    assert m.nombre_acces == 2
    assert m.revisite_moyenne_h == pytest.approx(5.0)     # débuts aux pas 2 et 7
    assert m.trou_max_h == pytest.approx(3.0)             # trous : 2 (bord), 3, 2 (bord)
    # Attentes : 2,1,0,0,3,2,1,0 ; les pas 8 et 9 (après le dernier accès) sont exclus → 9/8
    assert m.temps_reponse_moyen_h == pytest.approx(9 / 8)


def test_aucun_acces_convention_pessimiste():
    m = metriques_point(np.zeros(24, dtype=bool), pas_s=3600)
    assert m.nombre_acces == 0
    assert m.revisite_moyenne_h == pytest.approx(24.0)
    assert m.trou_max_h == pytest.approx(24.0)
    assert m.temps_reponse_moyen_h == pytest.approx(24.0)


def test_acces_dans_delai():
    rng = np.random.default_rng(0)
    toujours = np.ones(48, dtype=bool)
    jamais = np.zeros(48, dtype=bool)
    assert acces_dans_delai(toujours, 3600, 24, rng)
    assert not acces_dans_delai(jamais, 3600, 24, rng)
    with pytest.raises(ValueError):
        acces_dans_delai(toujours, 3600, 48, rng)

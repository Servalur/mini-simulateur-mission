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


# ---------------------------------------------------------------------------
# Position du plus long trou (chronogramme de l'interface)
# ---------------------------------------------------------------------------
def test_trou_maximal_serie_de_reference():
    """SERIE : trous [0, 2[, [4, 7[ et [8, 10[ → le plus long est [4, 7[ (3 pas)."""
    from simu_mission.revisite import trou_maximal

    assert trou_maximal(SERIE) == (4, 7)


def test_trou_maximal_coherent_avec_metriques_point():
    """Avec au moins deux accès, sa durée est le trou maximal de metriques_point."""
    from simu_mission.revisite import trou_maximal

    debut, fin = trou_maximal(SERIE)
    assert (fin - debut) * 1.0 == metriques_point(SERIE, 3600.0).trou_max_h


def test_trou_maximal_cas_limites():
    from simu_mission.revisite import trou_maximal

    assert trou_maximal(np.ones(5, dtype=bool)) == (0, 0)         # toujours visible : pas de trou
    assert trou_maximal(np.zeros(5, dtype=bool)) == (0, 5)        # jamais visible : toute la fenêtre
    assert trou_maximal(np.array([0, 1, 0, 0], dtype=bool)) == (2, 4)  # un seul accès : vrai trou de bord

"""Tests de l'orbitographie : valeurs de référence connues de mécanique spatiale."""

from datetime import datetime, timezone

import numpy as np
import pytest

from simu_mission.orbitographie import (
    OrbiteCirculaire,
    constellation_walker,
    inclinaison_heliosynchrone,
    positions_inertielles_constellation,
    vers_repere_terrestre,
)


def test_inclinaison_heliosynchrone_a_500_km():
    """Valeur de référence : une orbite héliosynchrone à 500 km est inclinée d'environ 97,4°."""
    assert np.degrees(inclinaison_heliosynchrone(500e3)) == pytest.approx(97.40, abs=0.05)


def test_inclinaison_heliosynchrone_impossible_tres_haut():
    """Au-delà d'environ 6 000 km, aucune orbite circulaire n'est héliosynchrone."""
    with pytest.raises(ValueError):
        inclinaison_heliosynchrone(8000e3)


def test_periode_a_500_km():
    """Période képlérienne à 500 km : environ 94,6 minutes."""
    orbite = OrbiteCirculaire(500e3, np.radians(97.4), 0.0, 0.0)
    assert orbite.periode_s / 60 == pytest.approx(94.6, abs=0.1)


def test_rayon_constant_sur_orbite_circulaire():
    """Sur une orbite circulaire, la distance au centre de la Terre reste égale à a."""
    orbite = OrbiteCirculaire(520e3, np.radians(97.5), 0.3, 1.2)
    positions = orbite.positions_inertielles(np.linspace(0, 86400, 500))
    assert np.allclose(np.linalg.norm(positions, axis=1), orbite.demi_grand_axe_m)


def test_walker_repartition_des_plans_et_des_satellites():
    """Walker 12/3/1 : 3 plans espacés de 120°, 4 satellites par plan espacés de 90°."""
    orbites = constellation_walker(520e3, np.radians(97.5), 12, 3, 1)
    assert len(orbites) == 12
    raans = sorted({round(np.degrees(o.raan0_rad), 6) for o in orbites})
    assert raans == pytest.approx([0.0, 120.0, 240.0])
    # Décalage de phasage entre le premier satellite du plan 0 et celui du plan 1 : f·360/t = 30°
    assert np.degrees(orbites[4].u0_rad - orbites[0].u0_rad) == pytest.approx(30.0)


def test_walker_parametres_invalides():
    """Un nombre de satellites non multiple du nombre de plans doit être refusé."""
    with pytest.raises(ValueError):
        constellation_walker(520e3, 1.7, 10, 3, 1)


def test_rotation_terrestre_conserve_les_distances():
    """Le passage au repère terrestre est une rotation : les normes sont inchangées."""
    orbites = constellation_walker(520e3, np.radians(97.5), 4, 2, 1)
    t_s = np.linspace(0, 3600, 50)
    inertiel = positions_inertielles_constellation(orbites, t_s)
    terrestre = vers_repere_terrestre(inertiel, datetime(2027, 3, 1, tzinfo=timezone.utc), t_s)
    assert np.allclose(np.linalg.norm(inertiel, axis=2), np.linalg.norm(terrestre, axis=2))

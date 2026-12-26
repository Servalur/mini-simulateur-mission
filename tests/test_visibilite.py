"""Tests de la visibilité sur des géométries dont on connaît la réponse."""

import numpy as np
import pytest

from simu_mission import constantes as cst
from simu_mission.visibilite import matrice_visibilite


def _satellite_au_zenith_de(lat_deg, lon_deg, altitude_m=500e3):
    """Position ECEF (1, 1, 3) d'un satellite à la verticale d'un point (approximation sphérique)."""
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    r = cst.RAYON_EQUATORIAL_M + altitude_m
    return np.array([[[r * np.cos(lat) * np.cos(lon), r * np.cos(lat) * np.sin(lon), r * np.sin(lat)]]])


def test_satellite_au_zenith_est_visible():
    pos = _satellite_au_zenith_de(0.0, 0.0)
    vis = matrice_visibilite(pos, np.array([0.0]), np.array([0.0]), masque_elevation_deg=10)
    assert vis.shape == (1, 1)
    assert vis[0, 0]


def test_satellite_aux_antipodes_invisible():
    pos = _satellite_au_zenith_de(0.0, 0.0)
    vis = matrice_visibilite(pos, np.array([0.0]), np.array([180.0]), masque_elevation_deg=0)
    assert not vis[0, 0]


def test_masque_elevation():
    """Un navire à 30° de longitude du point sous le satellite le voit sous l'horizon à 500 km."""
    pos = _satellite_au_zenith_de(0.0, 0.0)
    vis = matrice_visibilite(pos, np.array([0.0]), np.array([30.0]), masque_elevation_deg=0)
    assert not vis[0, 0]
    # À 10° de longitude (environ 1 100 km), l'élévation est faible mais positive
    vis_proche = matrice_visibilite(pos, np.array([0.0]), np.array([10.0]), masque_elevation_deg=0)
    assert vis_proche[0, 0]


def test_champ_antenne_limitant():
    """Un champ étroit autour du nadir exclut un navire décalé, même au-dessus du masque."""
    pos = _satellite_au_zenith_de(0.0, 0.0)
    lat, lon = np.array([0.0]), np.array([5.0])
    assert matrice_visibilite(pos, lat, lon, masque_elevation_deg=0)[0, 0]
    assert not matrice_visibilite(pos, lat, lon, masque_elevation_deg=0, demi_angle_champ_deg=20)[0, 0]


# ---------------------------------------------------------------------------
# Conversion ECEF → géodésique (trace au sol)
# ---------------------------------------------------------------------------
def test_aller_retour_geodetique():
    """geodetique_vers_ecef puis ecef_vers_geodetique doit redonner le point de départ."""
    from simu_mission.visibilite import ecef_vers_geodetique, geodetique_vers_ecef

    lat = np.array([0.0, 45.0, -60.0, 89.0, 12.5])
    lon = np.array([0.0, -30.0, 120.0, 179.0, -179.5])
    for hauteur_m in (0.0, 520e3):
        lat2, lon2, h2 = ecef_vers_geodetique(geodetique_vers_ecef(lat, lon, hauteur_m))
        assert np.allclose(lat2, lat, atol=1e-9)
        assert np.allclose(lon2, lon, atol=1e-9)
        assert np.allclose(h2, hauteur_m, atol=1e-3)   # au millimètre près


# ---------------------------------------------------------------------------
# Rayon de l'empreinte au sol : cas calculés à la main (R = 6 378 137 m, h = 520 km)
# ---------------------------------------------------------------------------
def test_rayon_empreinte_masque_calcule_a_la_main():
    """ε = 10° : R·cos ε/(R + h) = 6 378 137 × 0,984808 / 6 898 137 = 0,910570
    → arccos = 24,4157° → λ = 24,4157 − 10 = 14,4157°."""
    from simu_mission.visibilite import rayon_empreinte_masque_deg

    assert rayon_empreinte_masque_deg(520e3, 10.0) == pytest.approx(14.4157, abs=1e-4)


def test_rayon_empreinte_masque_nul_donne_l_horizon():
    """ε = 0 : λ = arccos(R/(R + h)) = arccos(0,924618) = 22,3893° (horizon géométrique)."""
    from simu_mission.visibilite import rayon_empreinte_masque_deg

    assert rayon_empreinte_masque_deg(520e3, 0.0) == pytest.approx(22.3893, abs=1e-4)
    assert rayon_empreinte_masque_deg(520e3, 90.0) == pytest.approx(0.0, abs=1e-9)  # zénith seul


def test_rayon_empreinte_champ_calcule_a_la_main():
    """η = 50° : (R + h)/R · sin η = 1,081529 × 0,766044 = 0,828499
    → arcsin = 55,9448° → λ = 55,9448 − 50 = 5,9448°."""
    from simu_mission.visibilite import rayon_empreinte_champ_deg

    assert rayon_empreinte_champ_deg(520e3, 50.0) == pytest.approx(5.9448, abs=1e-4)
    assert rayon_empreinte_champ_deg(520e3, 0.0) == pytest.approx(0.0, abs=1e-9)    # visée au nadir
    assert rayon_empreinte_champ_deg(520e3, None) is None                           # non limitant


def test_rayon_empreinte_champ_au_dela_de_l_horizon():
    """Au-delà de η = arcsin(R/(R + h)) = 67,61°, le cône déborde l'horizon : il ne limite plus."""
    from simu_mission.visibilite import rayon_empreinte_champ_deg

    assert rayon_empreinte_champ_deg(520e3, 67.0) is not None
    assert rayon_empreinte_champ_deg(520e3, 68.0) is None


def test_rayon_empreinte_prend_le_plus_petit():
    """Configuration d'exemple (masque 10°, champ 50°) : c'est le champ qui limite (5,94° < 14,42°)."""
    from simu_mission.visibilite import rayon_empreinte_deg

    assert rayon_empreinte_deg(520e3, 10.0, 50.0) == pytest.approx(5.9448, abs=1e-4)
    assert rayon_empreinte_deg(520e3, 10.0, None) == pytest.approx(14.4157, abs=1e-4)


def test_rayon_empreinte_coherent_avec_matrice_visibilite():
    """Un navire juste à l'intérieur du rayon est vu, juste à l'extérieur il ne l'est pas.

    Le rayon suppose une Terre sphérique alors que matrice_visibilite calcule sur
    l'ellipsoïde : on se place sur l'équateur, où les deux modèles coïncident presque,
    et on teste à ±0,1° du bord.
    """
    from simu_mission.visibilite import rayon_empreinte_deg

    rayon = rayon_empreinte_deg(520e3, 10.0, 50.0)
    pos = _satellite_au_zenith_de(0.0, 0.0, altitude_m=520e3)
    lon = np.array([rayon - 0.1, rayon + 0.1])
    vis = matrice_visibilite(pos, np.zeros(2), lon, masque_elevation_deg=10, demi_angle_champ_deg=50)
    assert vis[0, 0] and not vis[1, 0]


# ---------------------------------------------------------------------------
# Préfiltre (instants_utiles) : plus rapide, mais sans aucun effet sur le résultat
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("masque_deg, champ_deg", [(10, 50), (0, None), (5, 66), (30, 20)])
@pytest.mark.parametrize("mobiles", [False, True])
def test_prefiltre_sans_effet_sur_le_resultat(monkeypatch, masque_deg, champ_deg, mobiles):
    """Avec et sans préfiltre, la visibilité est identique, instant par instant."""
    from datetime import datetime, timezone

    from simu_mission import visibilite
    from simu_mission.orbitographie import (
        constellation_walker, positions_inertielles_constellation, vers_repere_terrestre,
    )

    t_s = np.arange(0, 86_400, 120.0)
    orbites = constellation_walker(700e3, np.radians(98.0), 6, 3, 1)
    positions = vers_repere_terrestre(
        positions_inertielles_constellation(orbites, t_s), datetime(2026, 3, 1, tzinfo=timezone.utc), t_s)
    lat, lon = np.array([62.0, 55.0, 70.0]), np.array([-10.0, 5.0, 12.0])   # loin de l'équateur : aplatissement
    if mobiles:   # chaque navire dérive de 3° pendant la journée
        derive = np.linspace(0, 3, t_s.size)
        lat, lon = lat[:, None] + derive, lon[:, None] - derive

    avec = matrice_visibilite(positions, lat, lon, masque_deg, champ_deg)
    monkeypatch.setattr(visibilite, "emprise_navires", lambda *_: None)     # désactive le préfiltre
    sans = matrice_visibilite(positions, lat, lon, masque_deg, champ_deg)
    assert sans.any() and np.array_equal(avec, sans)


def test_navires_mobiles_immobiles_donnent_le_meme_resultat():
    """Un navire « mobile » dont la position ne change pas est vu exactement comme un navire fixe."""
    pos = np.concatenate([_satellite_au_zenith_de(0.0, lon) for lon in (0.0, 4.0, 40.0)], axis=1)   # 3 instants
    lat, lon = np.array([1.0, -2.0]), np.array([3.0, 6.0])
    fixes = matrice_visibilite(pos, lat, lon, 10, 50)
    mobiles = matrice_visibilite(pos, np.tile(lat[:, None], 3), np.tile(lon[:, None], 3), 10, 50)
    assert np.array_equal(fixes, mobiles)

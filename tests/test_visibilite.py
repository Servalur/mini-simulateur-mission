"""Tests de la visibilité sur des géométries dont on connaît la réponse."""

import numpy as np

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

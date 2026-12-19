"""Tests du scénario : tirages dans la zone, reproductibilité, chargement du fichier d'exemple."""

from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Polygon

from simu_mission.scenario import charger_scenario, tirer_points_uniformes

RACINE = Path(__file__).resolve().parents[1]


def test_points_dans_la_zone():
    zone = Polygon([(-30, 0), (-20, 0), (-20, 10), (-30, 10)])
    lat, lon = tirer_points_uniformes(zone, 500, np.random.default_rng(1))
    assert lat.size == lon.size == 500
    assert shapely.contains_xy(zone, lon, lat).all()


def test_reproductibilite_meme_graine():
    """Même graine → mêmes navires : condition pour rejouer une étude en revue."""
    zone = Polygon([(-30, 0), (-20, 0), (-20, 10), (-30, 10)])
    a = tirer_points_uniformes(zone, 50, np.random.default_rng(42))
    b = tirer_points_uniformes(zone, 50, np.random.default_rng(42))
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])


def test_equirepartition_en_surface():
    """Sur une bande 0-60° N, la surface comprise entre l'équateur et une latitude φ
    est proportionnelle à sin(φ). Part attendue sous 30° : sin(30°) / sin(60°) ≈ 0,577.
    Un tirage uniforme en latitude donnerait 0,5 : le test détecte ce biais."""
    zone = Polygon([(0, 0), (10, 0), (10, 60), (0, 60)])
    lat, _ = tirer_points_uniformes(zone, 20000, np.random.default_rng(3))
    part = np.mean(lat < 30)
    assert abs(part - np.sin(np.radians(30)) / np.sin(np.radians(60))) < 0.02


def test_chargement_scenario_exemple():
    scenario = charger_scenario(RACINE / "config" / "scenario_peche_illegale.yaml")
    assert scenario.n_tirages > 0
    assert scenario.instants_s()[-1] == scenario.duree_h * 3600
    assert not scenario.zone.is_empty

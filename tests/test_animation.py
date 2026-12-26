"""Tests de l'animation : ce que montre la carte est bien ce que calcule l'étude."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import shapely

from simu_mission.animation import (
    PAS_AFFICHAGE_S, calculer_animation, decalages_satellites, decouper_zone, trace_reference,
)
from simu_mission.monte_carlo import executer, graines_tirages, tirer_conditions
from simu_mission.orbitographie import positions_inertielles_constellation, vers_repere_terrestre
from simu_mission.scenario import adapter_scenario, charger_scenario
from simu_mission.systeme import charger_systeme
from simu_mission.visibilite import ecef_vers_geodetique, matrice_visibilite

CONFIG = Path(__file__).resolve().parents[1] / "config"
SCENARIO = charger_scenario(CONFIG / "scenario_peche_illegale.yaml")
SEMAINE_S = SCENARIO.duree_h * 3600.0


def ecart_angulaire(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Écart entre deux longitudes (degrés), au plus court."""
    return np.abs((a - b + 180) % 360 - 180)


@pytest.mark.parametrize("fichier", ["systeme_etoile_12_4.yaml", "systeme_walker_12_4_1.yaml"])
def test_decalages_des_satellites_exacts(fichier):
    """Trajectoire de référence avancée de Δt et décalée en longitude = calcul direct du satellite.

    Sans interpolation, l'égalité doit être exacte, même après une semaine (à 1e-6° près, soit 10 cm).
    """
    systeme = charger_systeme(CONFIG / fichier)
    date = tirer_conditions(SCENARIO, int(graines_tirages(SCENARIO)[0])).date_debut
    t_s = np.linspace(0.0, SEMAINE_S, 200)

    def trajectoire(orbite, instants_s):
        """Latitude et longitude d'un satellite aux instants demandés."""
        positions = positions_inertielles_constellation([orbite], instants_s)
        lat, lon, _ = ecef_vers_geodetique(vers_repere_terrestre(positions, date, instants_s))
        return lat[0], lon[0]

    reference = replace(systeme.orbites[0], raan0_rad=0.0, u0_rad=0.0)
    for orbite, (avance_s, ecart_lon_deg) in zip(systeme.orbites, decalages_satellites(systeme), strict=True):
        lat, lon = trajectoire(orbite, t_s)
        lat_ref, lon_ref = trajectoire(reference, t_s + avance_s)
        assert np.abs(lat - lat_ref).max() < 1e-6
        assert ecart_angulaire(lon, lon_ref + ecart_lon_deg).max() < 1e-5


def test_interpolation_de_la_page_assez_fine():
    """La page interpole en ligne droite entre deux points par minute (positionSatellite, carte.js).

    Au-dessous de 45° de latitude, là où se trouve la zone, l'erreur reste sous 0,01° (1 km).
    """
    systeme = charger_systeme(CONFIG / "systeme_etoile_12_4.yaml")
    date = tirer_conditions(SCENARIO, int(graines_tirages(SCENARIO)[0])).date_debut
    trace_lat, trace_lon = trace_reference(systeme, date, SEMAINE_S)
    trace_lon = np.degrees(np.unwrap(np.radians(trace_lon)))      # sans saut à ±180°, pour interpoler
    t_trace = np.arange(trace_lat.size) * PAS_AFFICHAGE_S

    t_s = np.linspace(0.0, SEMAINE_S, 1009)
    directes = vers_repere_terrestre(positions_inertielles_constellation(systeme.orbites, t_s), date, t_s)
    lat, lon, _ = ecef_vers_geodetique(directes)
    for indice, (avance_s, ecart_lon_deg) in enumerate(decalages_satellites(systeme)):
        assert SEMAINE_S + avance_s <= t_trace[-1]                 # la trace est assez longue
        utiles = np.abs(lat[indice]) < 45
        lat_page = np.interp(t_s + avance_s, t_trace, trace_lat)[utiles]
        lon_page = np.interp(t_s + avance_s, t_trace, trace_lon)[utiles] + ecart_lon_deg
        assert np.abs(lat_page - lat[indice][utiles]).max() < 0.01
        assert ecart_angulaire(lon_page, lon[indice][utiles]).max() < 0.02


@pytest.mark.parametrize("options", [{}, {"navires_mobiles": True, "imprevus": True}])
def test_semaine_animee_est_le_premier_tirage(options):
    """Les accès dessinés redonnent la revisite moyenne et le trou du tirage n° 0 de l'étude."""
    scenario = adapter_scenario(SCENARIO, n_tirages=2, **options)
    systeme = charger_systeme(CONFIG / "systeme_etoile_12_4.yaml")
    animation = calculer_animation(scenario, systeme)
    tirage = executer(scenario, systeme, afficher_progression=False).tirages[0]

    assert animation.date_debut == tirage.date_debut and len(animation.navires) == tirage.nombre_navires
    assert np.mean([n.revisite_moyenne_h for n in animation.navires]) == pytest.approx(tirage.revisite_moyenne_h)
    trous_h = [(fin - debut) / 60 for debut, fin in (n.trou_max_min for n in animation.navires)]
    assert np.percentile(trous_h, 95) == pytest.approx(tirage.trou_max_p95_h)


def test_case_vue_en_meme_temps_que_le_navire_qui_l_occupe():
    """Un point de la zone et un navire au même endroit sont vus aux mêmes instants."""
    systeme = charger_systeme(CONFIG / "systeme_etoile_12_4.yaml")
    animation = calculer_animation(SCENARIO, systeme)
    _, lat, lon = decouper_zone(SCENARIO.zone, 1.0)
    t_s = SCENARIO.instants_s()
    positions = vers_repere_terrestre(positions_inertielles_constellation(systeme.orbites, t_s), animation.date_debut, t_s)
    visible = matrice_visibilite(positions, lat[:1], lon[:1], systeme.masque_elevation_deg, systeme.demi_angle_champ_deg)
    vu_min = visible.sum() * SCENARIO.pas_s / 60
    assert sum(fin - debut for debut, fin in animation.cases[0].acces_min) == pytest.approx(vu_min)


def test_cases_recouvrent_la_zone():
    """L'aire des cases retenues couvre au moins 98 % de la zone, et chaque point est dans sa case."""
    coins, lat, lon = decouper_zone(SCENARIO.zone, 1.0)
    assert len({tuple(c) for c in coins.tolist()}) == len(coins)
    assert ((lon >= coins[:, 0]) & (lon <= coins[:, 0] + 1) & (lat >= coins[:, 1]) & (lat <= coins[:, 1] + 1)).all()
    recouvrement = shapely.union_all([shapely.box(x, y, x + 1, y + 1) for x, y in coins]).intersection(SCENARIO.zone)
    assert recouvrement.area / SCENARIO.zone.area > 0.98


def test_navire_mobile_a_une_route():
    """Un navire mobile parcourt entre 2 et 12 nœuds × 168 h, soit 622 à 3 734 km ; immobile, 0 km."""
    systeme = charger_systeme(CONFIG / "systeme_walker_6_3_1.yaml")
    mobiles = calculer_animation(adapter_scenario(SCENARIO, navires_mobiles=True), systeme).navires
    assert all(622 <= n.distance_km <= 3734 and len(n.etapes) >= 2 for n in mobiles)
    fixes = calculer_animation(SCENARIO, systeme).navires
    assert all(n.distance_km == 0 and len(n.etapes) == 1 for n in fixes)

"""Tests des navires en mouvement : routes, vitesses, et effet nul sur le reste du tirage."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import shapely

from simu_mission import constantes as cst
from simu_mission.monte_carlo import graines_tirages, tirer_conditions
from simu_mission.navires import Route, cap_deg, distance_m, tirer_routes
from simu_mission.scenario import charger_scenario

SCENARIO = charger_scenario(Path(__file__).resolve().parents[1] / "config" / "scenario_peche_illegale.yaml")
SEMAINE_S = 7 * 86400.0


@pytest.fixture(scope="module")
def routes() -> list[Route]:
    """Routes de 40 navires partis du milieu de la zone, pendant une semaine."""
    centre = SCENARIO.zone.representative_point()
    return tirer_routes(
        SCENARIO.zone, np.full(40, centre.y), np.full(40, centre.x), SEMAINE_S, 2.0, 12.0, np.random.default_rng(5)
    )


def test_distance_un_degre():
    """Un degré de latitude, ou de longitude à l'équateur : R·π/180 = 111,32 km."""
    attendu = cst.RAYON_EQUATORIAL_M * np.pi / 180
    assert distance_m(0, 0, 1, 0) == pytest.approx(attendu, rel=1e-9)
    assert distance_m(0, 0, 0, 1) == pytest.approx(attendu, rel=1e-9)
    # À 60° de latitude, un degré de longitude est deux fois plus court
    assert distance_m(60, 0, 60, 1) == pytest.approx(attendu / 2, rel=1e-3)


def test_cap_quatre_directions():
    """Nord 0°, est 90°, sud 180°, ouest 270°."""
    for (lat, lon), attendu in {(1, 0): 0, (0, 1): 90, (-1, 0): 180, (0, -1): 270}.items():
        assert cap_deg(0, 0, lat, lon) == pytest.approx(attendu)


def test_position_a_mi_chemin():
    """Entre deux points de passage, le navire avance régulièrement."""
    route = Route(np.array([0.0, 100.0]), np.array([0.0, 2.0]), np.array([10.0, 14.0]), np.array([5.0]))
    lat, lon = route.positions(np.array([0.0, 50.0, 100.0]))
    assert lat == pytest.approx([0, 1, 2]) and lon == pytest.approx([10, 12, 14])


def test_routes_couvrent_toute_la_semaine(routes):
    """Un navire ne s'arrête jamais avant la fin de la fenêtre simulée."""
    for route in routes:
        assert route.t_s[0] == 0 and route.t_s[-1] >= SEMAINE_S
        assert (np.diff(route.t_s) > 0).all()


def test_navires_restent_dans_la_zone(routes):
    """La zone d'exemple est convexe : un trajet en ligne droite entre deux de ses points y reste."""
    t_s = np.linspace(0, SEMAINE_S, 500)
    zone = SCENARIO.zone.buffer(1e-9)   # tolérance d'arrondi sur les bords
    for route in routes:
        lat, lon = route.positions(t_s)
        assert shapely.contains_xy(zone, lon, lat).all()


def test_vitesse_annoncee_est_la_vitesse_reelle(routes):
    """Distance parcourue sur une étape / durée de l'étape = vitesse de l'étape, entre 2 et 12 nœuds."""
    for route in routes:
        distances = distance_m(route.lat_deg[:-1], route.lon_deg[:-1], route.lat_deg[1:], route.lon_deg[1:])
        vitesses = distances / np.diff(route.t_s) / cst.NOEUD_M_S
        assert vitesses == pytest.approx(route.vitesse_noeuds, rel=1e-6)
        assert (route.vitesse_noeuds >= 2).all() and (route.vitesse_noeuds <= 12).all()


def test_mouvement_ne_change_pas_le_reste_du_tirage():
    """Même date, mêmes positions de départ et mêmes instants d'intérêt, avec ou sans mouvement."""
    graine = int(graines_tirages(SCENARIO)[0])
    fixes = tirer_conditions(SCENARIO, graine)
    mobiles = tirer_conditions(replace(SCENARIO, navires_mobiles=True), graine)
    assert fixes.date_debut == mobiles.date_debut
    assert np.array_equal(fixes.lat_deg, mobiles.lat_deg) and np.array_equal(fixes.lon_deg, mobiles.lon_deg)
    assert fixes.rng.random() == mobiles.rng.random()
    # Au départ, chaque navire mobile est bien là où il serait s'il était immobile
    lat, lon = mobiles.positions(np.array([0.0]))
    assert np.array_equal(lat[:, 0], fixes.lat_deg) and np.array_equal(lon[:, 0], fixes.lon_deg)

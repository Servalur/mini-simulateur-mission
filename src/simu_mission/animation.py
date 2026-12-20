"""Animation : tout ce que la carte animée de l'interface affiche, calculé par le paquet.

L'interface web ne recalcule rien (règle de conception n° 1) : elle reçoit ici les
traces au sol, le rayon de l'empreinte, les navires et leurs accès, puis se contente
de les dessiner instant par instant.

Le tirage animé est le tirage n° 0 de l'étude Monte Carlo (graine du scénario) :
même date de début, mêmes navires. Ce que l'on voit sur la carte est donc un vrai
morceau de l'étude, pas une illustration à part.

Deux pas de temps distincts :
- pas d'affichage (60 s) pour les traces au sol : assez fin pour une animation fluide ;
- pas de calcul du scénario (30 s) pour les accès : le même que l'étude, pour que les
  accès affichés soient ceux qu'utilise la vérification.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from .monte_carlo import graines_tirages, tirer_conditions
from .orbitographie import positions_inertielles_constellation, vers_repere_terrestre
from .revisite import extraire_acces, trou_maximal
from .scenario import Scenario
from .systeme import Systeme
from .visibilite import (
    ecef_vers_geodetique,
    matrice_visibilite,
    rayon_empreinte_champ_deg,
    rayon_empreinte_deg,
    rayon_empreinte_masque_deg,
)

# Durée animée et pas d'affichage des traces au sol (choix d'interface, voir la spécification)
DUREE_ANIMATION_H = 24.0
PAS_AFFICHAGE_S = 60.0

# Indice du tirage animé : le premier tirage de l'étude
INDICE_TIRAGE_ANIME = 0


@dataclass(frozen=True)
class NavireAnime:
    """Un navire de la carte : position fixe (hypothèse H-010) et accès sur 24 h.

    acces_min : liste d'intervalles [début, fin] en minutes depuis le début de l'animation
    """

    lat_deg: float
    lon_deg: float
    acces_min: list[tuple[float, float]]


@dataclass(frozen=True)
class DonneesAnimation:
    """Données complètes de l'animation sur 24 h.

    date_debut : date de début du tirage animé (UTC)
    duree_h, pas_affichage_s, pas_calcul_s : durée et pas de temps
    plans : numéro de plan orbital de chaque satellite (pour les couleurs), liste (S,)
    traces_lat_deg, traces_lon_deg : traces au sol, tableaux (S, T_affichage)
    altitude_m : altitude de la constellation (m)
    rayon_empreinte_deg : rayon affiché autour du point sous chaque satellite (degrés)
    rayon_masque_deg, rayon_champ_deg : les deux rayons candidats (None si champ non limitant)
    navires : navires du tirage, avec leurs accès
    zone_vue_min : intervalles où au moins un navire est vu (union des accès), en minutes
    trou_max_min : (début, fin) du plus long trou de la zone, en minutes
    """

    date_debut: datetime
    duree_h: float
    pas_affichage_s: float
    pas_calcul_s: float
    plans: list[int]
    traces_lat_deg: np.ndarray
    traces_lon_deg: np.ndarray
    altitude_m: float
    rayon_empreinte_deg: float
    rayon_masque_deg: float
    rayon_champ_deg: float | None
    navires: list[NavireAnime]
    zone_vue_min: list[tuple[float, float]]
    trou_max_min: tuple[float, float]


def instants(duree_h: float, pas_s: float) -> np.ndarray:
    """Instants en secondes depuis le début, de 0 à duree_h inclus, au pas donné."""
    nombre_pas = int(round(duree_h * 3600.0 / pas_s))
    return np.arange(nombre_pas + 1) * pas_s


def intervalles_minutes(visible: np.ndarray, pas_s: float) -> list[tuple[float, float]]:
    """Convertit une série de visibilité en intervalles [début, fin] en minutes.

    Un échantillon visible d'indice k couvre l'instant k·pas ; un accès qui va des
    indices d (inclus) à f (exclu) devient l'intervalle [d·pas, f·pas] en minutes.
    """
    debuts, fins = extraire_acces(visible)
    pas_min = pas_s / 60.0
    return [(float(d * pas_min), float(f * pas_min)) for d, f in zip(debuts, fins)]


def numeros_de_plan(systeme: Systeme) -> list[int]:
    """Numéro de plan orbital (0, 1, …) de chaque satellite, déduit de son nœud ascendant."""
    raan = np.round([o.raan0_rad for o in systeme.orbites], 9)   # arrondi : égalité robuste
    valeurs = sorted(set(raan.tolist()))
    return [valeurs.index(r) for r in raan.tolist()]


def calculer_animation(scenario: Scenario, systeme: Systeme) -> DonneesAnimation:
    """Calcule les données de l'animation sur 24 h pour le tirage n° 0 de l'étude.

    Paramètres
    ----------
    scenario : le besoin (zone, navires, période, pas de calcul, graine)
    systeme : l'architecture animée

    Retourne
    --------
    Les DonneesAnimation, prêtes à être converties en JSON par l'API.
    """
    # --- Tirage animé : mêmes date et navires que le tirage n° 0 de l'étude ---
    graine = int(graines_tirages(scenario)[INDICE_TIRAGE_ANIME])
    conditions = tirer_conditions(scenario, graine)

    # --- Traces au sol au pas d'affichage ---
    t_affichage_s = instants(DUREE_ANIMATION_H, PAS_AFFICHAGE_S)
    positions = vers_repere_terrestre(
        positions_inertielles_constellation(systeme.orbites, t_affichage_s), conditions.date_debut, t_affichage_s
    )
    traces_lat, traces_lon, _ = ecef_vers_geodetique(positions)   # tableaux (S, T_affichage)

    # --- Accès des navires au pas de calcul du scénario (comme dans l'étude) ---
    t_calcul_s = instants(DUREE_ANIMATION_H, scenario.pas_s)
    positions_calcul = vers_repere_terrestre(
        positions_inertielles_constellation(systeme.orbites, t_calcul_s), conditions.date_debut, t_calcul_s
    )
    visible = matrice_visibilite(
        positions_calcul, conditions.lat_deg, conditions.lon_deg,
        systeme.masque_elevation_deg, systeme.demi_angle_champ_deg,
    )                                                               # (N, T_calcul)
    navires = [
        NavireAnime(float(lat), float(lon), intervalles_minutes(serie, scenario.pas_s))
        for lat, lon, serie in zip(conditions.lat_deg, conditions.lon_deg, visible)
    ]

    # --- Zone vue : au moins un navire observé ; plus long trou de cette série ---
    zone_vue = visible.any(axis=0)
    debut_trou, fin_trou = trou_maximal(zone_vue)
    pas_min = scenario.pas_s / 60.0

    # --- Empreinte au sol (aide visuelle, Terre sphérique) ---
    altitude_m = systeme.orbites[0].altitude_m        # constellation Walker : altitude commune
    return DonneesAnimation(
        date_debut=conditions.date_debut,
        duree_h=DUREE_ANIMATION_H,
        pas_affichage_s=PAS_AFFICHAGE_S,
        pas_calcul_s=scenario.pas_s,
        plans=numeros_de_plan(systeme),
        traces_lat_deg=traces_lat,
        traces_lon_deg=traces_lon,
        altitude_m=altitude_m,
        rayon_empreinte_deg=rayon_empreinte_deg(altitude_m, systeme.masque_elevation_deg, systeme.demi_angle_champ_deg),
        rayon_masque_deg=rayon_empreinte_masque_deg(altitude_m, systeme.masque_elevation_deg),
        rayon_champ_deg=rayon_empreinte_champ_deg(altitude_m, systeme.demi_angle_champ_deg),
        navires=navires,
        zone_vue_min=intervalles_minutes(zone_vue, scenario.pas_s),
        trou_max_min=(debut_trou * pas_min, fin_trou * pas_min),
    )

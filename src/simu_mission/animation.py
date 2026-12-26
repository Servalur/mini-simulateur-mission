"""Animation : tout ce que la carte animée de l'interface affiche, calculé par le paquet.

L'interface web ne recalcule rien (règle de conception n° 1) : elle reçoit ici les
traces au sol, le rayon de l'empreinte, les navires, leurs routes et leurs accès, puis se
contente de les dessiner instant par instant.

La semaine animée est le tirage n° 0 de l'étude Monte Carlo (graine du scénario) : même date
de début, mêmes navires, mêmes imprévus, même durée. Ce que l'on voit sur la carte est donc
un vrai morceau de l'étude, pas une illustration à part.

Deux pas de temps distincts :
- pas d'affichage (60 s) pour les traces au sol : assez fin pour une animation fluide ;
- pas de calcul du scénario (30 s) pour les accès : le même que l'étude, pour que les
  accès affichés soient ceux qu'utilise la vérification.

Une seule trace pour toute la constellation
-------------------------------------------
Une semaine de positions pour 24 satellites pèserait plusieurs mégaoctets. Or tous les
satellites d'une constellation Walker ont la même altitude et la même inclinaison : ils
décrivent la même trajectoire, décalée dans le temps et en longitude. On transmet donc la
trace d'un satellite de référence et, pour chaque satellite, ses deux décalages :
    latitude(t)  = latitude_ref(t + décalage)
    longitude(t) = longitude_ref(t + décalage) + écart de longitude
Ce n'est pas une approximation : l'égalité est exacte avec ce modèle d'orbite (voir
decalages_satellites), et un test le vérifie.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np
import shapely

from . import constantes as cst
from .monte_carlo import graines_tirages, tirer_conditions, tirer_imprevus
from .navires import cap_deg, distance_m
from .orbitographie import positions_inertielles_constellation, vers_repere_terrestre
from .revisite import extraire_acces, metriques_point, trou_maximal
from .scenario import Scenario
from .systeme import Systeme
from .visibilite import (
    ecef_vers_geodetique,
    matrice_visibilite,
    rayon_empreinte_champ_deg,
    rayon_empreinte_deg,
    rayon_empreinte_masque_deg,
)

# Pas d'affichage des traces au sol (choix d'interface, voir la spécification)
PAS_AFFICHAGE_S = 60.0

# Côté des cases qui colorent la zone selon sa surveillance (degrés)
TAILLE_CASE_DEG = 1.0

# Indice du tirage animé : le premier tirage de l'étude
INDICE_TIRAGE_ANIME = 0


@dataclass(frozen=True)
class SatelliteAnime:
    """Un satellite de la carte, décrit par rapport à la trace de référence.

    plan : numéro de son plan orbital (0, 1, …), pour la couleur
    decalage_s : avance sur le satellite de référence (s)
    ecart_lon_deg : écart de longitude à ajouter à la trace de référence (degrés)
    en_panne : hors service pendant toute la semaine animée (option « imprévus »)
    """

    plan: int
    decalage_s: float
    ecart_lon_deg: float
    en_panne: bool


@dataclass(frozen=True)
class EtapeNavire:
    """Une étape de la route d'un navire : départ, vitesse (nœuds) et cap (degrés)."""

    debut_min: float
    lat_deg: float
    lon_deg: float
    vitesse_noeuds: float
    cap_deg: float


@dataclass(frozen=True)
class NavireAnime:
    """Un navire de la carte pendant la semaine animée.

    etapes : points de passage ; un navire immobile n'en a qu'un, à vitesse nulle
    acces_min : intervalles [début, fin] où il est repéré, en minutes depuis le début
    nombre_acces, revisite_moyenne_h : bilan de la semaine (voir revisite.py)
    trou_max_min : (début, fin) de son plus long trou sans passage, en minutes
    distance_km : distance parcourue pendant la semaine
    """

    etapes: list[EtapeNavire]
    acces_min: list[tuple[float, float]]
    nombre_acces: int
    revisite_moyenne_h: float
    trou_max_min: tuple[float, float]
    distance_km: float


@dataclass(frozen=True)
class CaseZone:
    """Une case de la zone surveillée, pour colorer les endroits mal couverts.

    lat_min_deg, lon_min_deg : coin sud-ouest de la case (côté TAILLE_CASE_DEG)
    acces_min : intervalles où un satellite la voit, en minutes
    trou_max_min : durée de son plus long trou (min)
    """

    lat_min_deg: float
    lon_min_deg: float
    acces_min: list[tuple[float, float]]
    trou_max_min: float


@dataclass(frozen=True)
class DonneesAnimation:
    """Données complètes de l'animation d'une semaine.

    date_debut : date de début du tirage animé (UTC)
    duree_h, pas_affichage_s, pas_calcul_s : durée et pas de temps
    trace_lat_deg, trace_lon_deg : trace au sol du satellite de référence, au pas d'affichage ;
        elle dépasse la durée animée d'une révolution, pour les satellites en avance
    satellites : décalages de chaque satellite par rapport à cette trace
    altitude_m : altitude de la constellation (m)
    rayon_empreinte_deg : rayon affiché autour du point sous chaque satellite (degrés)
    rayon_masque_deg, rayon_champ_deg : les deux rayons candidats (None si champ non limitant)
    navires : navires du tirage, avec leurs routes et leurs accès
    zone_vue_min : intervalles où au moins un navire est vu (union des accès), en minutes
    trou_max_min : (début, fin) du plus long trou de la zone, en minutes
    cases : surveillance de la zone, case par case
    """

    date_debut: datetime
    duree_h: float
    pas_affichage_s: float
    pas_calcul_s: float
    trace_lat_deg: np.ndarray
    trace_lon_deg: np.ndarray
    satellites: list[SatelliteAnime]
    altitude_m: float
    rayon_empreinte_deg: float
    rayon_masque_deg: float
    rayon_champ_deg: float | None
    navires: list[NavireAnime]
    zone_vue_min: list[tuple[float, float]]
    trou_max_min: tuple[float, float]
    cases: list[CaseZone]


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


def decalages_satellites(systeme: Systeme) -> list[tuple[float, float]]:
    """Décalage dans le temps (s) et écart de longitude (degrés) de chaque satellite.

    Satellite de référence : même altitude, même inclinaison, nœud ascendant et argument de
    latitude nuls au départ. Un satellite parti avec l'argument de latitude u₀ est en avance
    de Δt = u₀ / (du/dt). Pendant ce temps, le plan orbital tourne de (dΩ/dt)·Δt et la Terre
    de ω·Δt : l'écart de longitude vaut donc Ω₀ − (dΩ/dt)·Δt + ω·Δt, constant dans le temps.
    """
    rotation_terre_rad_s = 2 * np.pi * cst.TOURS_TERRE_PAR_JOUR / 86400.0
    decalages = []
    for orbite in systeme.orbites:
        d_raan, d_u = orbite.derives_j2()
        avance_s = float(np.mod(orbite.u0_rad, 2 * np.pi)) / d_u
        ecart_rad = orbite.raan0_rad + (rotation_terre_rad_s - d_raan) * avance_s
        decalages.append((avance_s, float(np.mod(np.degrees(ecart_rad) + 180.0, 360.0) - 180.0)))
    return decalages


def trace_reference(systeme: Systeme, date_debut: datetime, duree_s: float) -> tuple[np.ndarray, np.ndarray]:
    """Trace au sol (latitudes, longitudes en degrés) du satellite de référence.

    Elle couvre la durée demandée plus une révolution, car un satellite a au plus une
    révolution d'avance sur la référence.
    """
    reference = replace(systeme.orbites[0], raan0_rad=0.0, u0_rad=0.0)
    nombre_pas = int(np.ceil((duree_s + reference.periode_s) / PAS_AFFICHAGE_S)) + 1
    t_s = np.arange(nombre_pas + 1) * PAS_AFFICHAGE_S
    positions = vers_repere_terrestre(positions_inertielles_constellation([reference], t_s), date_debut, t_s)
    lat, lon, _ = ecef_vers_geodetique(positions)
    return lat[0], lon[0]


def decouper_zone(zone: shapely.Geometry, taille_deg: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Découpe la zone en cases carrées.

    Retourne
    --------
    (coins, lat_deg, lon_deg) : coins sud-ouest (C, 2) en [longitude, latitude], et point
    représentatif de chaque case. Pour une case à cheval sur le bord, c'est le centre de sa
    partie située dans la zone. Les cases dont moins d'un vingtième est dans la zone sont ignorées.
    """
    lon_min, lat_min, lon_max, lat_max = zone.bounds
    coins, lats, lons = [], [], []
    for lat in np.arange(np.floor(lat_min / taille_deg) * taille_deg, lat_max, taille_deg):
        for lon in np.arange(np.floor(lon_min / taille_deg) * taille_deg, lon_max, taille_deg):
            partie = shapely.box(lon, lat, lon + taille_deg, lat + taille_deg).intersection(zone)
            if partie.area >= taille_deg**2 / 20:
                coins.append((float(lon), float(lat)))
                lats.append(partie.centroid.y)
                lons.append(partie.centroid.x)
    return np.array(coins), np.array(lats), np.array(lons)


def _etapes(conditions, indice: int, duree_s: float) -> tuple[list[EtapeNavire], float]:
    """Étapes de la route d'un navire et distance parcourue (km) pendant la fenêtre."""
    if conditions.routes is None:
        immobile = EtapeNavire(0.0, float(conditions.lat_deg[indice]), float(conditions.lon_deg[indice]), 0.0, 0.0)
        return [immobile], 0.0
    route = conditions.routes[indice]
    caps = cap_deg(route.lat_deg[:-1], route.lon_deg[:-1], route.lat_deg[1:], route.lon_deg[1:])
    etapes = [
        EtapeNavire(float(t) / 60.0, float(lat), float(lon), float(vitesse), float(cap))
        for t, lat, lon, vitesse, cap in zip(route.t_s, route.lat_deg, route.lon_deg, route.vitesse_noeuds, caps)
    ]
    # Point d'arrivée de la dernière étape, au-delà de la fenêtre : utile pour interpoler
    etapes.append(EtapeNavire(float(route.t_s[-1]) / 60.0, float(route.lat_deg[-1]), float(route.lon_deg[-1]), 0.0, 0.0))
    # Distance : étapes terminées, plus la fraction faite de l'étape en cours à la fin de la fenêtre
    longueurs = distance_m(route.lat_deg[:-1], route.lon_deg[:-1], route.lat_deg[1:], route.lon_deg[1:])
    parcouru = np.clip((duree_s - route.t_s[:-1]) / np.diff(route.t_s), 0.0, 1.0)
    return etapes, float((longueurs * parcouru).sum() / 1e3)


def calculer_animation(scenario: Scenario, systeme: Systeme) -> DonneesAnimation:
    """Calcule les données de l'animation pour le tirage n° 0 de l'étude.

    Paramètres
    ----------
    scenario : le besoin (zone, navires, période, pas de calcul, graine) et ses options
    systeme : l'architecture animée

    Retourne
    --------
    Les DonneesAnimation, prêtes à être converties en JSON par l'API.
    """
    duree_s = scenario.duree_h * 3600.0
    pas_min = scenario.pas_s / 60.0

    # --- Tirage animé : mêmes date, navires, routes et imprévus que le tirage n° 0 de l'étude ---
    graine = int(graines_tirages(scenario)[INDICE_TIRAGE_ANIME])
    conditions = tirer_conditions(scenario, graine)
    imprevus = tirer_imprevus(scenario, systeme, graine)

    # --- Accès des navires au pas de calcul du scénario (exactement comme dans l'étude) ---
    t_s = scenario.instants_s()
    positions = vers_repere_terrestre(
        positions_inertielles_constellation(systeme.orbites, t_s), conditions.date_debut, t_s
    )
    lat, lon = conditions.positions(t_s)
    visible = matrice_visibilite(
        positions, lat, lon, systeme.masque_elevation_deg, systeme.demi_angle_champ_deg, imprevus
    )                                                               # (N, T)

    navires = []
    for indice, serie in enumerate(visible):
        etapes, distance_km = _etapes(conditions, indice, duree_s)
        metriques = metriques_point(serie, scenario.pas_s)
        debut, fin = trou_maximal(serie)
        navires.append(NavireAnime(
            etapes, intervalles_minutes(serie, scenario.pas_s), metriques.nombre_acces,
            metriques.revisite_moyenne_h, (debut * pas_min, fin * pas_min), distance_km,
        ))

    # --- Zone vue : au moins un navire observé ; plus long trou de cette série ---
    zone_vue = visible.any(axis=0)
    debut_trou, fin_trou = trou_maximal(zone_vue)

    # --- Surveillance de la zone, case par case : satellites en service, qu'il y ait un navire ou non ---
    en_panne = np.zeros(len(systeme.orbites), dtype=bool) if imprevus is None else imprevus.en_panne
    coins, lat_cases, lon_cases = decouper_zone(scenario.zone, TAILLE_CASE_DEG)
    visible_cases = matrice_visibilite(
        positions[~en_panne], lat_cases, lon_cases, systeme.masque_elevation_deg, systeme.demi_angle_champ_deg
    )
    cases = []
    for (lon_min, lat_min), serie in zip(coins, visible_cases):
        debut, fin = trou_maximal(serie)
        cases.append(CaseZone(
            float(lat_min), float(lon_min), intervalles_minutes(serie, scenario.pas_s), (fin - debut) * pas_min
        ))

    # --- Trace de référence et décalage de chaque satellite ---
    trace_lat, trace_lon = trace_reference(systeme, conditions.date_debut, duree_s)
    satellites = [
        SatelliteAnime(plan, avance_s, ecart_lon_deg, bool(panne))
        for plan, (avance_s, ecart_lon_deg), panne in zip(
            numeros_de_plan(systeme), decalages_satellites(systeme), en_panne)
    ]

    # --- Empreinte au sol (aide visuelle, Terre sphérique) ---
    altitude_m = systeme.orbites[0].altitude_m        # constellation Walker : altitude commune
    return DonneesAnimation(
        date_debut=conditions.date_debut,
        duree_h=scenario.duree_h,
        pas_affichage_s=PAS_AFFICHAGE_S,
        pas_calcul_s=scenario.pas_s,
        trace_lat_deg=trace_lat,
        trace_lon_deg=trace_lon,
        satellites=satellites,
        altitude_m=altitude_m,
        rayon_empreinte_deg=rayon_empreinte_deg(altitude_m, systeme.masque_elevation_deg, systeme.demi_angle_champ_deg),
        rayon_masque_deg=rayon_empreinte_masque_deg(altitude_m, systeme.masque_elevation_deg),
        rayon_champ_deg=rayon_empreinte_champ_deg(altitude_m, systeme.demi_angle_champ_deg),
        navires=navires,
        zone_vue_min=intervalles_minutes(zone_vue, scenario.pas_s),
        trou_max_min=(debut_trou * pas_min, fin_trou * pas_min),
        cases=cases,
    )

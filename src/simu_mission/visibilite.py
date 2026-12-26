"""Visibilité : à quels instants au moins un satellite voit-il chaque navire ?

Deux contraintes géométriques, vérifiées à chaque pas de temps :
1. élévation du satellite vue depuis le navire supérieure au masque ;
2. (optionnel) navire dans le champ de l'antenne, c'est-à-dire angle entre
   le nadir du satellite et la direction du navire inférieur au demi-angle du champ.

Les navires peuvent être immobiles ou en mouvement, et des imprévus (pannes, passages ratés)
peuvent s'ajouter à la géométrie : voir navires.py et imprevus.py.
"""

from __future__ import annotations

import numpy as np

from . import constantes as cst
from .imprevus import Imprevus
from .orbitographie import PositionsTerrestres


def geodetique_vers_ecef(lat_deg: np.ndarray, lon_deg: np.ndarray, h_m: float = 0.0) -> np.ndarray:
    """Convertit des positions géodésiques WGS84 en coordonnées terrestres ECEF.

    Paramètres
    ----------
    lat_deg, lon_deg : latitudes et longitudes en degrés, tableaux (N,)
    h_m : hauteur au-dessus de l'ellipsoïde (0 pour un navire)

    Retourne
    --------
    Tableau (N, 3) en mètres.
    """
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    # Rayon de courbure dans le premier vertical
    n = cst.RAYON_EQUATORIAL_M / np.sqrt(1 - cst.EXCENTRICITE2 * np.sin(lat) ** 2)
    x = (n + h_m) * np.cos(lat) * np.cos(lon)
    y = (n + h_m) * np.cos(lat) * np.sin(lon)
    z = (n * (1 - cst.EXCENTRICITE2) + h_m) * np.sin(lat)
    return np.column_stack((x, y, z))


def ecef_vers_geodetique(positions_ecef: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convertit des positions terrestres ECEF en latitude, longitude et hauteur WGS84.

    Inverse de geodetique_vers_ecef. Sert à tracer la trace au sol d'un satellite :
    le point sous le satellite a la même latitude et la même longitude que lui.

    Méthode : itération classique sur la latitude (convergence au millimètre en
    quelques itérations pour des altitudes d'orbite basse).

    Paramètres
    ----------
    positions_ecef : tableau (..., 3) en mètres

    Retourne
    --------
    (lat_deg, lon_deg, h_m) : tableaux de forme (...), en degrés et en mètres.
    """
    x, y, z = positions_ecef[..., 0], positions_ecef[..., 1], positions_ecef[..., 2]
    lon = np.arctan2(y, x)
    p = np.hypot(x, y)                                   # distance à l'axe des pôles

    # Première estimation : latitude obtenue en négligeant la hauteur
    lat = np.arctan2(z, p * (1 - cst.EXCENTRICITE2))
    for _ in range(ITERATIONS_GEODETIQUE):
        n = cst.RAYON_EQUATORIAL_M / np.sqrt(1 - cst.EXCENTRICITE2 * np.sin(lat) ** 2)
        h = p / np.cos(lat) - n
        lat = np.arctan2(z, p * (1 - cst.EXCENTRICITE2 * n / (n + h)))

    # Hauteur finale, recalculée avec la latitude convergée
    n = cst.RAYON_EQUATORIAL_M / np.sqrt(1 - cst.EXCENTRICITE2 * np.sin(lat) ** 2)
    h = p / np.cos(lat) - n
    return np.degrees(lat), np.degrees(lon), h


# Nombre d'itérations de ecef_vers_geodetique : 5 suffisent largement (erreur < 1 mm)
ITERATIONS_GEODETIQUE = 5


def rayon_empreinte_masque_deg(altitude_m: float, masque_elevation_deg: float) -> float:
    """Rayon de la zone vue au-dessus du masque d'élévation (angle au centre de la Terre).

    Formule (Terre sphérique de rayon R, satellite à l'altitude h, masque ε) :
        λ = arccos(R·cos ε / (R + h)) − ε

    Paramètres
    ----------
    altitude_m : altitude du satellite (m)
    masque_elevation_deg : élévation minimale ε (degrés)

    Retourne
    --------
    λ en degrés. Exemple : h = 520 km, ε = 10° → λ ≈ 14,41°.
    """
    rayon = cst.RAYON_EQUATORIAL_M
    eps = np.radians(masque_elevation_deg)
    return float(np.degrees(np.arccos(rayon * np.cos(eps) / (rayon + altitude_m)) - eps))


def rayon_empreinte_champ_deg(altitude_m: float, demi_angle_champ_deg: float | None) -> float | None:
    """Rayon de la zone couverte par le champ de l'antenne (angle au centre de la Terre).

    Formule (Terre sphérique, demi-angle η du champ autour du nadir) :
        λ = arcsin((R + h)/R · sin η) − η

    Paramètres
    ----------
    altitude_m : altitude du satellite (m)
    demi_angle_champ_deg : demi-angle η du champ (degrés), None = non limitant

    Retourne
    --------
    λ en degrés, ou None si le champ ne limite pas : champ non défini, ou cône si
    large qu'il déborde l'horizon ((R + h)/R · sin η > 1).
    Exemple : h = 520 km, η = 50° → λ ≈ 5,94°.
    """
    if demi_angle_champ_deg is None:
        return None
    rayon = cst.RAYON_EQUATORIAL_M
    eta = np.radians(demi_angle_champ_deg)
    sinus = (rayon + altitude_m) / rayon * np.sin(eta)
    if sinus > 1.0:
        return None   # le cône d'antenne voit au-delà de l'horizon : il ne limite pas
    return float(np.degrees(np.arcsin(sinus) - eta))


def rayon_empreinte_deg(altitude_m: float, masque_elevation_deg: float, demi_angle_champ_deg: float | None) -> float:
    """Rayon de l'empreinte au sol : le plus petit des rayons « masque » et « champ ».

    Sert à l'affichage de la carte (cercle autour du point sous le satellite). Ce rayon
    repose sur une Terre sphérique : c'est une aide visuelle. Les accès et les verdicts,
    eux, viennent de matrice_visibilite, qui calcule sur l'ellipsoïde WGS84.

    Retourne
    --------
    Rayon en degrés d'arc de grand cercle.
    """
    masque = rayon_empreinte_masque_deg(altitude_m, masque_elevation_deg)
    champ = rayon_empreinte_champ_deg(altitude_m, demi_angle_champ_deg)
    return masque if champ is None else min(masque, champ)


def verticale_locale(lat_deg: np.ndarray, lon_deg: np.ndarray) -> np.ndarray:
    """Vecteurs unitaires de la verticale locale (normale à l'ellipsoïde), tableau (N, 3)."""
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


# Marge du préfiltre (degrés d'arc) : couvre l'aplatissement de la Terre, que les formules de
# rayon ci-dessus ignorent (écart inférieur à 0,5°). Trop grande, elle ne coûte que du temps.
MARGE_PREFILTRE_DEG = 2.0


def emprise_navires(lat_deg: np.ndarray, lon_deg: np.ndarray) -> tuple[np.ndarray, float] | None:
    """Centre et rayon d'un cercle qui contient tous les navires, à tous les instants.

    Retourne
    --------
    (centre, rayon_deg) : vecteur unitaire (3,) et rayon en degrés d'arc. None si les navires
    sont trop dispersés pour que le préfiltre serve à quelque chose (plus d'un quart de tour).
    """
    lat_min, lat_max = float(np.min(lat_deg)), float(np.max(lat_deg))
    lon_min, lon_max = float(np.min(lon_deg)), float(np.max(lon_deg))
    if lon_max - lon_min > 90.0 or lat_max - lat_min > 90.0:
        return None
    centre = verticale_locale(np.array([(lat_min + lat_max) / 2]), np.array([(lon_min + lon_max) / 2]))[0]
    # Points les plus éloignés du centre : les coins du rectangle, ou le milieu de ses côtés
    lats = np.array([lat_min, lat_max, (lat_min + lat_max) / 2])
    grille_lat, grille_lon = np.meshgrid(lats, np.array([lon_min, lon_max]))
    coins = verticale_locale(grille_lat.ravel(), grille_lon.ravel())
    return centre, float(np.degrees(np.arccos(np.clip(coins @ centre, -1.0, 1.0)).max()))


def instants_utiles(positions: PositionsTerrestres, indice: int, emprise: tuple[np.ndarray, float],
                    masque_elevation_deg: float, demi_angle_champ_deg: float | None) -> np.ndarray:
    """Indices des instants où un satellite est assez proche des navires pour en voir un.

    Un satellite en orbite basse n'est au-dessus d'une zone donnée que quelques pour cent du
    temps. Écarter d'abord les autres instants rend le calcul environ dix fois plus rapide,
    sans rien changer au résultat : le critère est volontairement trop large.

    Paramètres
    ----------
    positions, indice : positions de la constellation, et numéro du satellite étudié
    emprise : centre et rayon du cercle qui contient les navires (voir emprise_navires)
    masque_elevation_deg, demi_angle_champ_deg : limites de visibilité du capteur
    """
    centre, rayon_navires_deg = emprise
    projection, distance = positions.proximite(indice, centre)
    # Rayon vu au sol, calculé avec l'altitude la plus haute : c'est le plus grand possible
    altitude_m = float(distance.max()) - cst.RAYON_EQUATORIAL_M
    rayon_vu_deg = rayon_empreinte_deg(altitude_m, masque_elevation_deg, None)
    if demi_angle_champ_deg is not None:
        # Rayon polaire (le plus petit) : la Terre y est plus loin du satellite, le champ plus large
        rapport = float(distance.max()) / (cst.RAYON_EQUATORIAL_M * (1 - cst.APLATISSEMENT))
        sinus = rapport * np.sin(np.radians(demi_angle_champ_deg))
        if sinus < 1.0:
            rayon_vu_deg = min(rayon_vu_deg, float(np.degrees(np.arcsin(sinus))) - demi_angle_champ_deg)
    limite_deg = min(180.0, rayon_vu_deg + rayon_navires_deg + MARGE_PREFILTRE_DEG)
    return np.flatnonzero(projection >= np.cos(np.radians(limite_deg)) * distance)


def matrice_visibilite(
    positions_sat_ecef: np.ndarray | PositionsTerrestres,
    lat_deg: np.ndarray,
    lon_deg: np.ndarray,
    masque_elevation_deg: float,
    demi_angle_champ_deg: float | None = None,
    imprevus: Imprevus | None = None,
) -> np.ndarray:
    """Calcule la visibilité de chaque navire par au moins un satellite.

    Paramètres
    ----------
    positions_sat_ecef : positions des satellites en ECEF : tableau (S, T, 3) en mètres, ou
        PositionsTerrestres (calcul à la demande, bien plus rapide)
    lat_deg, lon_deg : positions des navires (degrés) ; tableaux (N,) pour des navires
        immobiles, ou (N, T) pour des navires en mouvement
    masque_elevation_deg : élévation minimale exigée
    demi_angle_champ_deg : demi-angle du champ de l'antenne (None = non limitant)
    imprevus : pannes et passages ratés à appliquer (None = tout fonctionne)

    Retourne
    --------
    Tableau booléen (N, T) : True si au moins un satellite voit (et repère) le navire.

    Remarque d'implémentation
    -------------------------
    Au lieu de construire les vecteurs satellite → navire (tableau S×T×N×3, très lourd),
    on développe les produits scalaires : tout se ramène à des produits matriciels, et
    seulement aux instants où le satellite est assez proche (voir instants_utiles).
    """
    positions = positions_sat_ecef
    if isinstance(positions, np.ndarray):
        positions = PositionsTerrestres.depuis_tableau(positions)
    mobiles = lat_deg.ndim == 2
    nombre_navires, nombre_instants = lat_deg.shape[0], positions.nombre_instants
    sin_masque = np.sin(np.radians(masque_elevation_deg))
    cos_champ = None if demi_angle_champ_deg is None else np.cos(np.radians(demi_angle_champ_deg))
    emprise = emprise_navires(lat_deg, lon_deg)

    if not mobiles:   # navires immobiles : géométrie calculée une seule fois
        points = geodetique_vers_ecef(lat_deg, lon_deg)                   # positions des navires (N, 3)
        verticales = verticale_locale(lat_deg, lon_deg)                   # verticales locales (N, 3)
        point_scal_verticale = np.einsum("ij,ij->i", points, verticales)  # r_navire · verticale (N,)
        norme2_points = np.einsum("ij,ij->i", points, points)             # |r_navire|² (N,)

    visible = np.zeros((nombre_navires, nombre_instants), dtype=bool)

    for indice in range(positions.nombre_satellites):     # boucle sur les satellites
        if imprevus is not None and imprevus.en_panne[indice]:
            continue                                      # satellite hors service : il ne voit rien
        instants = (np.arange(nombre_instants) if emprise is None else
                    instants_utiles(positions, indice, emprise, masque_elevation_deg, demi_angle_champ_deg))
        if instants.size == 0:
            continue
        pos = positions.positions(indice, instants)       # K instants utiles : pos (K, 3)

        if mobiles:   # la géométrie des navires change à chaque instant : tableaux (K, N, 3)
            lat_k, lon_k = lat_deg[:, instants].T, lon_deg[:, instants].T
            points = geodetique_vers_ecef(lat_k.ravel(), lon_k.ravel()).reshape(*lat_k.shape, 3)
            verticales = verticale_locale(lat_k.ravel(), lon_k.ravel()).reshape(*lat_k.shape, 3)
            point_scal_verticale = np.einsum("kni,kni->kn", points, verticales)
            norme2_points = np.einsum("kni,kni->kn", points, points)
            sat_scal_verticale = np.einsum("ki,kni->kn", pos, verticales)
            sat_scal_point = np.einsum("ki,kni->kn", pos, points)
        else:
            sat_scal_verticale = pos @ verticales.T       # r_sat · verticale (K, N)
            sat_scal_point = pos @ points.T               # r_sat · r_navire (K, N)
        norme2_sat = np.einsum("ij,ij->i", pos, pos)      # |r_sat|² (K,)

        # Distance navire-satellite : |r_sat − r_navire|² = |r_sat|² + |r_navire|² − 2 r_sat·r_navire
        distance = np.sqrt(norme2_sat[:, None] + norme2_points - 2 * sat_scal_point)

        # Sinus de l'élévation : composante verticale de la ligne de visée, rapportée à sa longueur
        sin_elevation = (sat_scal_verticale - point_scal_verticale) / distance
        vu = sin_elevation >= sin_masque

        if cos_champ is not None:
            # Angle au nadir : entre −r_sat (vers le centre de la Terre) et r_navire − r_sat
            cos_nadir = (norme2_sat[:, None] - sat_scal_point) / (np.sqrt(norme2_sat)[:, None] * distance)
            vu &= cos_nadir >= cos_champ

        if imprevus is not None:
            vu = imprevus.retirer_passages_rates(vu, instants)

        visible[:, instants] |= vu.T                      # « au moins un satellite »

    return visible

"""Visibilité : à quels instants au moins un satellite voit-il chaque navire ?

Deux contraintes géométriques, vérifiées à chaque pas de temps :
1. élévation du satellite vue depuis le navire supérieure au masque ;
2. (optionnel) navire dans le champ de l'antenne, c'est-à-dire angle entre
   le nadir du satellite et la direction du navire inférieur au demi-angle du champ.
"""

from __future__ import annotations

import numpy as np

from . import constantes as cst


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


def matrice_visibilite(
    positions_sat_ecef: np.ndarray,
    lat_deg: np.ndarray,
    lon_deg: np.ndarray,
    masque_elevation_deg: float,
    demi_angle_champ_deg: float | None = None,
) -> np.ndarray:
    """Calcule la visibilité de chaque navire par au moins un satellite.

    Paramètres
    ----------
    positions_sat_ecef : positions des satellites en ECEF, tableau (S, T, 3) en mètres
    lat_deg, lon_deg : positions des navires, tableaux (N,)
    masque_elevation_deg : élévation minimale exigée
    demi_angle_champ_deg : demi-angle du champ de l'antenne (None = non limitant)

    Retourne
    --------
    Tableau booléen (N, T) : True si au moins un satellite voit le navire à cet instant.

    Remarque d'implémentation
    -------------------------
    Au lieu de construire les vecteurs satellite → navire (tableau S×T×N×3, très lourd),
    on développe les produits scalaires : tout se ramène à des produits matriciels (T, N).
    """
    points = geodetique_vers_ecef(lat_deg, lon_deg)          # positions des navires (N, 3)
    verticales = verticale_locale(lat_deg, lon_deg)           # verticales locales (N, 3)

    sin_masque = np.sin(np.radians(masque_elevation_deg))
    cos_champ = None if demi_angle_champ_deg is None else np.cos(np.radians(demi_angle_champ_deg))

    point_scal_verticale = np.einsum("ij,ij->i", points, verticales)  # r_navire · verticale (N,)
    norme2_points = np.einsum("ij,ij->i", points, points)             # |r_navire|² (N,)

    visible = np.zeros((points.shape[0], positions_sat_ecef.shape[1]), dtype=bool)

    for pos in positions_sat_ecef:                        # boucle sur les satellites : pos (T, 3)
        sat_scal_verticale = pos @ verticales.T           # r_sat · verticale (T, N)
        sat_scal_point = pos @ points.T                   # r_sat · r_navire (T, N)
        norme2_sat = np.einsum("ij,ij->i", pos, pos)      # |r_sat|² (T,)

        # Distance navire-satellite : |r_sat − r_navire|² = |r_sat|² + |r_navire|² − 2 r_sat·r_navire
        distance = np.sqrt(norme2_sat[:, None] + norme2_points[None, :] - 2 * sat_scal_point)

        # Sinus de l'élévation : composante verticale de la ligne de visée, rapportée à sa longueur
        sin_elevation = (sat_scal_verticale - point_scal_verticale[None, :]) / distance
        vu = sin_elevation >= sin_masque

        if cos_champ is not None:
            # Angle au nadir : entre −r_sat (vers le centre de la Terre) et r_navire − r_sat
            cos_nadir = (norme2_sat[:, None] - sat_scal_point) / (np.sqrt(norme2_sat)[:, None] * distance)
            vu &= cos_nadir >= cos_champ

        visible |= vu.T                                    # « au moins un satellite »

    return visible

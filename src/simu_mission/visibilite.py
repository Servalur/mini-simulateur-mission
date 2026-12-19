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

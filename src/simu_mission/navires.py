"""Navires en mouvement : la route suivie par chaque navire pendant la fenêtre simulée.

Modèle retenu (hypothèse H-013), volontairement simple et classique (« points de passage
aléatoires ») :
1. le navire part de sa position initiale, la même que dans l'étude à navires immobiles ;
2. il choisit une destination au hasard dans la zone et une vitesse au hasard ;
3. il s'y rend en ligne droite sur la carte (latitude et longitude varient régulièrement) ;
4. arrivé, il choisit une nouvelle destination, et ainsi de suite jusqu'à la fin.

Conséquence à connaître : avec ce modèle, les navires passent plus souvent au milieu de la
zone que sur ses bords. Les trajets ne décrivent aucun navire réel.

Une route est décrite par ses points de passage seulement : la position à un instant
quelconque s'en déduit par interpolation linéaire. L'interface reçoit ces mêmes points et
fait la même interpolation : le navire affiché est donc bien celui de l'étude.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import shapely

from . import constantes as cst
from .scenario import tirer_points_uniformes

# Taille de la réserve de destinations tirées d'un coup : un tirage groupé est bien plus
# rapide qu'un tirage point par point (voir tirer_points_uniformes)
TAILLE_RESERVE = 1000


@dataclass(frozen=True)
class Route:
    """Route d'un navire : n points de passage, donc n − 1 étapes.

    t_s : instant de passage à chaque point (s depuis le début), tableau (n,) croissant
    lat_deg, lon_deg : coordonnées des points de passage (degrés), tableaux (n,)
    vitesse_noeuds : vitesse sur chaque étape (nœuds), tableau (n − 1,)
    """

    t_s: np.ndarray
    lat_deg: np.ndarray
    lon_deg: np.ndarray
    vitesse_noeuds: np.ndarray

    def positions(self, t_s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Latitudes et longitudes du navire (degrés) aux instants demandés (s)."""
        return np.interp(t_s, self.t_s, self.lat_deg), np.interp(t_s, self.t_s, self.lon_deg)


def distance_m(lat1_deg, lon1_deg, lat2_deg, lon2_deg):
    """Distance à la surface de la Terre (m), formule de haversine sur une Terre sphérique.

    L'écart avec l'ellipsoïde reste inférieur à 0,6 %, sans importance pour une durée de trajet.
    Accepte des nombres ou des tableaux.
    """
    phi1, phi2 = np.radians(lat1_deg), np.radians(lat2_deg)
    demi_dphi, demi_dlambda = (phi2 - phi1) / 2, np.radians(np.subtract(lon2_deg, lon1_deg)) / 2
    a = np.sin(demi_dphi) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(demi_dlambda) ** 2
    return 2 * cst.RAYON_EQUATORIAL_M * np.arcsin(np.sqrt(a))


def cap_deg(lat1_deg, lon1_deg, lat2_deg, lon2_deg):
    """Cap moyen d'une étape (degrés, 0 = nord, 90 = est), pour l'affichage.

    Sur une étape courte, le déplacement vers l'est est réduit du cosinus de la latitude.
    """
    nord = np.subtract(lat2_deg, lat1_deg)
    est = np.subtract(lon2_deg, lon1_deg) * np.cos(np.radians(np.add(lat1_deg, lat2_deg) / 2))
    return np.mod(np.degrees(np.arctan2(est, nord)), 360.0)


def tirer_routes(
    zone: shapely.Geometry,
    lat_deg: np.ndarray,
    lon_deg: np.ndarray,
    duree_s: float,
    vitesse_min_noeuds: float,
    vitesse_max_noeuds: float,
    rng: np.random.Generator,
) -> list[Route]:
    """Tire au hasard la route de chaque navire, de sa position initiale à la fin de la fenêtre.

    Paramètres
    ----------
    zone : zone d'intérêt, où sont choisies les destinations
    lat_deg, lon_deg : positions initiales des navires (degrés), tableaux (N,)
    duree_s : durée à couvrir (s) ; la dernière étape se termine toujours après cette durée
    vitesse_min_noeuds, vitesse_max_noeuds : bornes de la vitesse, tirée à chaque étape
    rng : générateur réservé aux mouvements (distinct de celui des positions initiales)

    Retourne
    --------
    Une Route par navire, dans le même ordre que les positions initiales.
    """
    # Réserve de destinations, partagée par tous les navires et regarnie quand elle est vide
    reserve_lat, reserve_lon = tirer_points_uniformes(zone, TAILLE_RESERVE, rng)
    suivant = 0

    routes: list[Route] = []
    for lat0, lon0 in zip(lat_deg, lon_deg):
        temps, lats, lons, vitesses = [0.0], [float(lat0)], [float(lon0)], []
        while temps[-1] < duree_s:
            if suivant == TAILLE_RESERVE:
                reserve_lat, reserve_lon = tirer_points_uniformes(zone, TAILLE_RESERVE, rng)
                suivant = 0
            lat, lon = float(reserve_lat[suivant]), float(reserve_lon[suivant])
            suivant += 1
            vitesse = float(rng.uniform(vitesse_min_noeuds, vitesse_max_noeuds))
            duree_etape_s = distance_m(lats[-1], lons[-1], lat, lon) / (vitesse * cst.NOEUD_M_S)
            temps.append(temps[-1] + float(duree_etape_s))
            lats.append(lat)
            lons.append(lon)
            vitesses.append(vitesse)
        routes.append(Route(np.array(temps), np.array(lats), np.array(lons), np.array(vitesses)))
    return routes


def positions_flotte(routes: list[Route], t_s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Positions de tous les navires à tous les instants : deux tableaux (N, T) en degrés."""
    positions = [route.positions(t_s) for route in routes]
    return np.stack([p[0] for p in positions]), np.stack([p[1] for p in positions])

"""Orbitographie : constellation Walker en orbites circulaires, propagation analytique J2.

Ce module répond à la question « où sont les satellites à chaque instant ? ».

Choix de modélisation (à défendre en revue) :
- orbites circulaires, propagées analytiquement avec les seules dérives séculaires
  dues à J2 : l'aplatissement de la Terre fait tourner le plan orbital (précession
  nodale) et modifie légèrement la vitesse du satellite sur son orbite ;
- rotation de la Terre décrite par l'angle de rotation terrestre (ERA, convention
  IAU 2000), en assimilant UTC à UT1 (écart inférieur à 0,9 s, négligeable ici) ;
- pas de traînée atmosphérique ni d'harmoniques supérieures du champ de gravité :
  acceptable sur une semaine pour des statistiques de couverture et de revisite.

Pourquoi pas SGP4 / Skyfield dans cette version :
- le calcul analytique est entièrement vectorisé, donc rapide dans une boucle Monte Carlo ;
- chaque formule se justifie en une ligne, sans boîte noire.
Skyfield ou Orekit deviendront utiles pour exploiter des TLE réels ou monter en fidélité.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from . import constantes as cst


# ---------------------------------------------------------------------------
# Une orbite circulaire
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class OrbiteCirculaire:
    """Orbite circulaire décrite à l'époque de référence (début de la simulation).

    Attributs
    ---------
    altitude_m : altitude au-dessus du rayon équatorial terrestre (m)
    inclinaison_rad : inclinaison du plan orbital sur l'équateur (rad)
    raan0_rad : ascension droite du nœud ascendant à l'époque, c'est-à-dire
        l'orientation du plan orbital dans l'espace inertiel (rad)
    u0_rad : argument de latitude à l'époque, position du satellite sur son orbite
        comptée depuis le nœud ascendant (rad)
    """

    altitude_m: float
    inclinaison_rad: float
    raan0_rad: float
    u0_rad: float

    @property
    def demi_grand_axe_m(self) -> float:
        """Rayon de l'orbite circulaire : a = R_équatorial + altitude (m)."""
        return cst.RAYON_EQUATORIAL_M + self.altitude_m

    @property
    def mouvement_moyen_rad_s(self) -> float:
        """Vitesse angulaire képlérienne : n = √(μ / a³) (rad/s)."""
        return float(np.sqrt(cst.MU_TERRE / self.demi_grand_axe_m**3))

    @property
    def periode_s(self) -> float:
        """Période orbitale képlérienne : T = 2π / n (s). Environ 94,6 min à 500 km."""
        return float(2 * np.pi / self.mouvement_moyen_rad_s)

    def derives_j2(self) -> tuple[float, float]:
        """Dérives séculaires dues à J2 pour une orbite circulaire.

        Retourne
        --------
        (d_raan, d_u) en rad/s :
            d_raan : vitesse de rotation du plan orbital (précession nodale)
            d_u    : vitesse de l'argument de latitude (mouvement moyen corrigé de J2)
        """
        n = self.mouvement_moyen_rad_s
        # Facteur sans dimension commun à toutes les dérives J2
        k = cst.J2 * (cst.RAYON_EQUATORIAL_M / self.demi_grand_axe_m) ** 2
        cos_i = np.cos(self.inclinaison_rad)

        # Précession nodale : négative pour i < 90°, positive pour i > 90° (cas héliosynchrone)
        d_raan = -1.5 * n * k * cos_i

        # du/dt = dω/dt + dM/dt ; pour une excentricité nulle, les deux corrections J2 se regroupent
        d_u = n * (1 + 0.75 * k * (8 * cos_i**2 - 2))
        return float(d_raan), float(d_u)

    def positions_inertielles(self, t_s: np.ndarray) -> np.ndarray:
        """Positions du satellite dans un repère inertiel géocentrique.

        Paramètres
        ----------
        t_s : instants en secondes depuis l'époque, tableau (T,)

        Retourne
        --------
        Tableau (T, 3) des positions en mètres.
        """
        d_raan, d_u = self.derives_j2()
        raan = self.raan0_rad + d_raan * t_s   # orientation du plan à chaque instant
        u = self.u0_rad + d_u * t_s            # position sur l'orbite à chaque instant
        a, i = self.demi_grand_axe_m, self.inclinaison_rad

        cos_r, sin_r = np.cos(raan), np.sin(raan)
        cos_u, sin_u = np.cos(u), np.sin(u)

        # Passage du plan orbital au repère inertiel (rotations successives Ω, i, u)
        x = a * (cos_r * cos_u - sin_r * sin_u * np.cos(i))
        y = a * (sin_r * cos_u + cos_r * sin_u * np.cos(i))
        z = a * (sin_u * np.sin(i))
        return np.column_stack((x, y, z))


# ---------------------------------------------------------------------------
# Orbite héliosynchrone
# ---------------------------------------------------------------------------
def inclinaison_heliosynchrone(altitude_m: float) -> float:
    """Inclinaison (rad) qui rend une orbite circulaire héliosynchrone.

    Le plan orbital doit tourner d'un tour par an, au rythme du Soleil apparent :
        dΩ/dt = 2π / année tropique.
    On inverse la formule de précession nodale J2 :
        cos i = −(dΩ/dt) / (1,5 · n · J2 · (R/a)²)
    Exemple de contrôle : à 500 km d'altitude, i ≈ 97,4°.
    """
    a = cst.RAYON_EQUATORIAL_M + altitude_m
    n = np.sqrt(cst.MU_TERRE / a**3)
    k = cst.J2 * (cst.RAYON_EQUATORIAL_M / a) ** 2
    d_raan_cible = 2 * np.pi / cst.ANNEE_TROPIQUE_S
    cos_i = -d_raan_cible / (1.5 * n * k)
    if abs(cos_i) > 1:
        raise ValueError(
            f"Aucune orbite héliosynchrone circulaire n'existe à {altitude_m / 1e3:.0f} km d'altitude."
        )
    return float(np.arccos(cos_i))


# ---------------------------------------------------------------------------
# Constellation Walker
# ---------------------------------------------------------------------------
def constellation_walker(
    altitude_m: float,
    inclinaison_rad: float,
    nombre_satellites: int,
    nombre_plans: int,
    phasage: int,
    etalement_raan_deg: float = 360.0,
    raan_origine_deg: float = 0.0,
) -> list[OrbiteCirculaire]:
    """Génère une constellation Walker t/p/f.

    t = nombre_satellites, p = nombre_plans, f = phasage (0 ≤ f < p) :
    - les p plans sont répartis régulièrement sur `etalement_raan_deg` en ascension droite
      (360° : Walker delta ; 180° : Walker étoile, typique des orbites quasi polaires) ;
    - les s = t/p satellites d'un même plan sont espacés de 360°/s ;
    - d'un plan au suivant, les satellites sont décalés de f · 360°/t.
    """
    if nombre_satellites % nombre_plans != 0:
        raise ValueError("Le nombre de satellites doit être un multiple du nombre de plans.")
    if not 0 <= phasage < nombre_plans:
        raise ValueError("Le phasage f doit vérifier 0 <= f < nombre de plans.")

    satellites_par_plan = nombre_satellites // nombre_plans
    orbites: list[OrbiteCirculaire] = []
    for j in range(nombre_plans):
        # Orientation du plan j
        raan = np.radians(raan_origine_deg + j * etalement_raan_deg / nombre_plans)
        for k in range(satellites_par_plan):
            # Position du satellite k dans le plan j : espacement régulier + décalage de phasage
            u = 2 * np.pi * k / satellites_par_plan + 2 * np.pi * phasage * j / nombre_satellites
            orbites.append(OrbiteCirculaire(altitude_m, inclinaison_rad, float(raan), float(u)))
    return orbites


# ---------------------------------------------------------------------------
# Rotation de la Terre et passage au repère terrestre
# ---------------------------------------------------------------------------
def jour_julien(date: datetime) -> float:
    """Jour julien (UTC) d'une date munie d'un fuseau horaire."""
    if date.tzinfo is None:
        raise ValueError("La date doit porter un fuseau horaire (par exemple UTC).")
    return date.timestamp() / 86400.0 + cst.JOUR_JULIEN_EPOQUE_UNIX


def angle_rotation_terre(jj: np.ndarray | float) -> np.ndarray:
    """Angle de rotation de la Terre (ERA, IAU 2000), en rad, ramené dans [0, 2π[."""
    jours_depuis_j2000 = np.asarray(jj) - cst.JOUR_JULIEN_J2000
    tours = 0.7790572732640 + 1.00273781191135448 * jours_depuis_j2000
    return 2 * np.pi * np.mod(tours, 1.0)


def positions_inertielles_constellation(orbites: list[OrbiteCirculaire], t_s: np.ndarray) -> np.ndarray:
    """Positions inertielles de toute la constellation, tableau (S, T, 3) en mètres.

    Elles ne dépendent pas de la date de début : on les calcule une seule fois,
    puis chaque tirage Monte Carlo ne fait que les tourner avec la Terre.
    """
    return np.stack([orbite.positions_inertielles(t_s) for orbite in orbites])


def vers_repere_terrestre(positions_inertielles: np.ndarray, date_debut: datetime, t_s: np.ndarray) -> np.ndarray:
    """Passe des positions inertielles (S, T, 3) au repère terrestre tournant (ECEF).

    La Terre tourne d'un angle θ(t) autour de l'axe des pôles ; un point fixe dans
    l'espace inertiel « recule » donc de θ dans le repère terrestre.
    """
    jj = jour_julien(date_debut) + t_s / 86400.0
    theta = angle_rotation_terre(jj)                     # angle de la Terre à chaque instant (T,)
    cos_t, sin_t = np.cos(theta), np.sin(theta)

    x, y, z = positions_inertielles[..., 0], positions_inertielles[..., 1], positions_inertielles[..., 2]
    sortie = np.empty_like(positions_inertielles)
    sortie[..., 0] = cos_t * x + sin_t * y               # rotation d'angle −θ autour de l'axe z
    sortie[..., 1] = -sin_t * x + cos_t * y
    sortie[..., 2] = z
    return sortie

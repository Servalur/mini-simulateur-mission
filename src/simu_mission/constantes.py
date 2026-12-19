"""Constantes physiques et calendaires utilisées par le simulateur.

Regroupées ici pour qu'aucune valeur « magique » ne traîne dans le code :
en revue, on doit pouvoir dire d'où vient chaque nombre.
"""

# --- Terre (modèle WGS84) ---------------------------------------------------
MU_TERRE = 3.986004418e14            # paramètre gravitationnel μ = G·M_Terre (m³/s²)
RAYON_EQUATORIAL_M = 6_378_137.0     # demi-grand axe de l'ellipsoïde WGS84 (m)
APLATISSEMENT = 1 / 298.257223563    # aplatissement de l'ellipsoïde WGS84
EXCENTRICITE2 = APLATISSEMENT * (2 - APLATISSEMENT)  # carré de l'excentricité de l'ellipsoïde
J2 = 1.08263e-3                      # coefficient zonal J2 : effet de l'aplatissement sur la gravité

# --- Temps -------------------------------------------------------------------
ANNEE_TROPIQUE_S = 365.2421897 * 86400.0  # durée d'une année tropique (s), utile pour l'héliosynchronisme
JOUR_JULIEN_J2000 = 2451545.0             # jour julien de l'époque de référence J2000.0
JOUR_JULIEN_EPOQUE_UNIX = 2440587.5       # jour julien du 1er janvier 1970 à 0 h UTC

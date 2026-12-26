"""Imprévus : ce qui empêche un satellite pourtant bien placé de repérer un navire.

Deux aléas, activés ensemble par l'option « imprévus » (désactivée par défaut) :
- panne (hypothèse H-015) : au début de chaque tirage, chaque satellite a une petite
  probabilité d'être hors service pour toute la fenêtre simulée ;
- passage raté (hypothèse H-014) : quand un satellite passe au-dessus d'un navire, il ne le
  repère qu'avec une certaine probabilité (radar du navire éteint, signal brouillé…). Le
  sort est tiré une fois par passage et par navire, pas à chaque instant.

C'est un modèle d'attente : le module « détection RF » de la feuille de route calculera un
jour cette probabilité à partir de la physique du signal, au lieu de la fixer.
"""

from __future__ import annotations

import numpy as np


class Imprevus:
    """Imprévus d'un tirage : satellites en panne et passages ratés.

    Paramètres
    ----------
    rng : générateur réservé aux imprévus de ce tirage
    nombre_satellites : taille de la constellation
    probabilite_panne : probabilité qu'un satellite soit hors service pendant la fenêtre
    probabilite_detection : probabilité de repérer un navire à chaque passage

    Attribut
    --------
    en_panne : tableau booléen (S,), True pour un satellite hors service
    """

    def __init__(
        self, rng: np.random.Generator, nombre_satellites: int,
        probabilite_panne: float, probabilite_detection: float,
    ) -> None:
        self._rng = rng
        self._probabilite_detection = probabilite_detection
        self.en_panne = rng.random(nombre_satellites) < probabilite_panne

    def retirer_passages_rates(self, vu: np.ndarray, instants: np.ndarray) -> np.ndarray:
        """Efface, pour un satellite, les passages pendant lesquels un navire n'est pas repéré.

        Paramètres
        ----------
        vu : tableau booléen (K, N) : le satellite est-il en position de voir le navire ?
        instants : indices de temps des K lignes, tableau (K,) croissant ; un saut entre deux
            indices marque la frontière entre deux passages

        Retourne
        --------
        Un tableau de même forme, où les passages ratés sont mis à False.
        """
        if vu.size == 0:
            return vu
        # Un passage commence quand le navire devient visible, ou après un saut dans le temps
        suite = np.diff(instants, prepend=instants[0] - 2) == 1
        precedent = np.zeros_like(vu)
        precedent[1:] = vu[:-1]
        debut = vu & ~(precedent & suite[:, None])
        # Numéro du passage en cours pour chaque navire : 1 pour le premier, 2 pour le deuxième…
        numero = np.cumsum(debut, axis=0)
        # Un tirage au sort par passage et par navire
        repere = self._rng.random((int(numero.max()) + 1, vu.shape[1])) < self._probabilite_detection
        return vu & np.take_along_axis(repere, numero, axis=0)

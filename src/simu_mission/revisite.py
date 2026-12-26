"""Revisite : métriques de couverture pour un navire, à partir de sa série de visibilité.

Définitions retenues (à écrire noir sur blanc, car elles varient d'un outil à l'autre) :
- accès : suite ininterrompue d'instants où le navire est visible ;
- intervalle de revisite : temps entre les débuts de deux accès successifs ;
- trou de couverture : temps sans aucun accès. Les trous en bord de fenêtre sont tronqués
  (on n'en voit pas le début ou la fin) : ce sont des minorants des vrais trous ;
- temps de réponse : pour un instant quelconque, attente jusqu'au prochain accès
  (nul si le navire est visible). Les instants après le dernier accès sont exclus,
  car on ne connaît pas l'attente réelle (données censurées).

Convention pessimiste : moins de deux accès → revisite et trou maximal fixés à la
durée de la fenêtre ; aucun accès → temps de réponse fixé à la durée de la fenêtre.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MetriquesRevisite:
    """Métriques de revisite d'un navire sur la fenêtre simulée."""

    nombre_acces: int
    revisite_moyenne_h: float
    trou_max_h: float
    temps_reponse_moyen_h: float


def extraire_acces(visible: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Repère les accès dans une série booléenne.

    Retourne
    --------
    (debuts, fins) : indices de début (inclus) et de fin (exclue) de chaque accès.
    Exemple : [F, T, T, F, T] → débuts [1, 4], fins [3, 5].
    """
    # On encadre la série de False pour détecter aussi les accès qui touchent les bords
    bord = np.concatenate(([0], visible.astype(np.int8), [0]))
    variations = np.diff(bord)
    debuts = np.flatnonzero(variations == 1)   # passage invisible → visible
    fins = np.flatnonzero(variations == -1)    # passage visible → invisible
    return debuts, fins


def metriques_point(visible: np.ndarray, pas_s: float) -> MetriquesRevisite:
    """Calcule les métriques de revisite d'un navire.

    Paramètres
    ----------
    visible : série booléenne de visibilité (T,)
    pas_s : pas de temps de la série (s)
    """
    pas_h = pas_s / 3600.0
    longueur = visible.size
    duree_fenetre_h = longueur * pas_h
    debuts, fins = extraire_acces(visible)
    nombre_acces = debuts.size

    # --- Intervalle de revisite moyen (entre débuts d'accès successifs) ---
    if nombre_acces >= 2:
        revisite_moyenne_h = float(np.mean(np.diff(debuts)) * pas_h)
    else:
        revisite_moyenne_h = duree_fenetre_h       # convention pessimiste

    # --- Trou de couverture maximal (trous intérieurs + trous tronqués en bord) ---
    if nombre_acces >= 2:
        trous = np.concatenate(([debuts[0]], debuts[1:] - fins[:-1], [longueur - fins[-1]]))
        trou_max_h = float(trous.max() * pas_h)
    else:
        trou_max_h = duree_fenetre_h               # convention pessimiste

    # --- Temps de réponse moyen ---
    indices_visibles = np.flatnonzero(visible)
    if indices_visibles.size == 0:
        temps_reponse_moyen_h = duree_fenetre_h    # convention pessimiste
    else:
        # Dans un trou de L pas suivi d'un accès, les attentes valent L, L−1, … 1 : leur somme est
        # L(L+1)/2. Elle est nulle pendant les accès. Les instants après le dernier accès sont exclus.
        longueurs_trous = np.concatenate(([debuts[0]], debuts[1:] - fins[:-1]))
        somme_attentes = int((longueurs_trous * (longueurs_trous + 1) // 2).sum())
        nombre_instants = int(indices_visibles[-1]) + 1
        temps_reponse_moyen_h = float(somme_attentes / nombre_instants * pas_h)

    return MetriquesRevisite(nombre_acces, revisite_moyenne_h, trou_max_h, temps_reponse_moyen_h)


def acces_dans_delai(visible: np.ndarray, pas_s: float, delai_h: float, rng: np.random.Generator) -> bool:
    """Essai de Bernoulli du cas d'usage : le navire est-il vu dans le délai utile ?

    On tire un instant uniforme (le moment où le navire devient intéressant),
    puis on regarde s'il existe un accès dans les `delai_h` heures qui suivent.
    """
    pas_delai = int(round(delai_h * 3600.0 / pas_s))
    if pas_delai >= visible.size:
        raise ValueError("Le délai doit être plus court que la fenêtre simulée.")
    depart = int(rng.integers(0, visible.size - pas_delai))
    return bool(visible[depart : depart + pas_delai + 1].any())


def trou_maximal(visible: np.ndarray) -> tuple[int, int]:
    """Position du plus long trou de couverture dans une série de visibilité.

    Sert au chronogramme de l'interface, qui met ce trou en évidence. Les trous en bord
    de fenêtre comptent (tronqués, comme dans metriques_point). Contrairement à
    metriques_point, aucune convention pessimiste n'est appliquée : avec un seul accès,
    on renvoie vraiment le plus long des deux trous de bord.

    Paramètres
    ----------
    visible : série booléenne de visibilité (T,)

    Retourne
    --------
    (debut, fin) : indices de début (inclus) et de fin (exclue) du plus long trou.
    (0, 0) si la série est visible partout ; (0, T) si elle n'est jamais visible.
    En cas d'égalité, le premier trou est retenu.
    """
    longueur = visible.size
    debuts, fins = extraire_acces(visible)
    # Les trous commencent à la fin d'un accès (ou au début de la fenêtre)
    # et se terminent au début de l'accès suivant (ou à la fin de la fenêtre).
    debuts_trous = np.concatenate(([0], fins))
    fins_trous = np.concatenate((debuts, [longueur]))
    durees = fins_trous - debuts_trous
    if durees.max() <= 0:
        return 0, 0                                 # aucun trou : visible tout le temps
    plus_long = int(np.argmax(durees))              # argmax rend le premier en cas d'égalité
    return int(debuts_trous[plus_long]), int(fins_trous[plus_long])

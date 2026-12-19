"""Statistiques : intervalles de confiance pour démontrer la conformité.

Deux méthodes :
- Clopper-Pearson : bornes exactes d'une proportion (succès / essais), la méthode
  classique des démonstrations de fiabilité. Elle suppose des essais indépendants ;
  ici, les navires d'un même tirage partagent la même géométrie de constellation,
  ce qui rend cette hypothèse optimiste. À mentionner dans le rapport.
- Bootstrap par tirage : on rééchantillonne les tirages (indépendants entre eux)
  pour estimer l'incertitude sur la moyenne d'une métrique. Il respecte la
  corrélation entre navires d'un même tirage.

Les bornes sont UNILATÉRALES au niveau de confiance demandé :
pour une exigence « ≤ seuil », c'est la borne supérieure qui compte, et inversement.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import beta


def bornes_clopper_pearson(succes: int, essais: int, confiance: float) -> tuple[float, float]:
    """Bornes unilatérales exactes d'une proportion (méthode de Clopper-Pearson).

    Paramètres
    ----------
    succes : nombre de succès observés
    essais : nombre d'essais
    confiance : niveau de confiance, par exemple 0,95

    Retourne
    --------
    (borne_inf, borne_sup) : la vraie proportion est supérieure à borne_inf avec la
    confiance demandée, et inférieure à borne_sup avec la même confiance.
    Exemple de contrôle : 10 succès sur 10 essais → borne_inf = 0,05^(1/10) ≈ 0,741.
    """
    if essais <= 0 or not 0 <= succes <= essais:
        raise ValueError("Il faut 0 <= succès <= essais et essais > 0.")
    risque = 1.0 - confiance
    borne_inf = 0.0 if succes == 0 else float(beta.ppf(risque, succes, essais - succes + 1))
    borne_sup = 1.0 if succes == essais else float(beta.ppf(confiance, succes + 1, essais - succes))
    return borne_inf, borne_sup


def bornes_bootstrap(
    valeurs: np.ndarray,
    confiance: float,
    n_reechantillons: int = 5000,
    rng: np.random.Generator | None = None,
) -> tuple[float, float, float]:
    """Moyenne et bornes unilatérales par bootstrap percentile.

    Paramètres
    ----------
    valeurs : une valeur par tirage Monte Carlo
    confiance : niveau de confiance, par exemple 0,95
    n_reechantillons : nombre de rééchantillonnages bootstrap
    rng : générateur aléatoire (fixé pour la reproductibilité)

    Retourne
    --------
    (estimation, borne_inf, borne_sup)
    """
    valeurs = np.asarray(valeurs, dtype=float)
    if valeurs.size < 2:
        raise ValueError("Le bootstrap demande au moins deux tirages.")
    rng = rng if rng is not None else np.random.default_rng()

    # Chaque ligne est un rééchantillonnage avec remise des tirages
    indices = rng.integers(0, valeurs.size, size=(n_reechantillons, valeurs.size))
    moyennes = valeurs[indices].mean(axis=1)

    estimation = float(valeurs.mean())
    borne_inf = float(np.quantile(moyennes, 1.0 - confiance))
    borne_sup = float(np.quantile(moyennes, confiance))
    return estimation, borne_inf, borne_sup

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


# ---------------------------------------------------------------------------
# Convergence : comment l'estimation et l'intervalle évoluent avec le nombre de tirages
# ---------------------------------------------------------------------------
def convergence_bootstrap(
    valeurs: np.ndarray,
    confiance: float,
    n_reechantillons: int,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Moyenne et bornes bootstrap calculées sur les n premiers tirages, pour n = 1 … N.

    Montre pourquoi on fait « assez » de tirages : l'intervalle se resserre puis
    l'estimation se stabilise. Avec un seul tirage, le bootstrap n'a pas de sens :
    les bornes valent NaN.

    Paramètres
    ----------
    valeurs : une valeur par tirage, tableau (N,)
    confiance : niveau de confiance des bornes unilatérales
    n_reechantillons : rééchantillonnages par point (moins que pour le verdict,
        car la courbe a N points ; le coût total croît comme N²)
    rng : générateur aléatoire (fixé pour la reproductibilité)

    Retourne
    --------
    (estimations, bornes_inf, bornes_sup) : trois tableaux (N,).
    """
    valeurs = np.asarray(valeurs, dtype=float)
    total = valeurs.size
    estimations = np.cumsum(valeurs) / np.arange(1, total + 1)   # moyenne des n premiers
    bornes_inf = np.full(total, np.nan)
    bornes_sup = np.full(total, np.nan)
    for n in range(2, total + 1):
        indices = rng.integers(0, n, size=(n_reechantillons, n))
        moyennes = valeurs[:n][indices].mean(axis=1)
        bornes_inf[n - 1] = np.quantile(moyennes, 1.0 - confiance)
        bornes_sup[n - 1] = np.quantile(moyennes, confiance)
    return estimations, bornes_inf, bornes_sup


def convergence_clopper_pearson(
    succes_par_tirage: np.ndarray,
    essais_par_tirage: np.ndarray,
    confiance: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Proportion et bornes de Clopper-Pearson cumulées après 1, 2, … N tirages.

    Paramètres
    ----------
    succes_par_tirage : nombre de navires vus dans le délai, par tirage (N,)
    essais_par_tirage : nombre de navires, par tirage (N,)
    confiance : niveau de confiance des bornes unilatérales

    Retourne
    --------
    (estimations, bornes_inf, bornes_sup) : trois tableaux (N,).
    """
    succes = np.cumsum(np.asarray(succes_par_tirage, dtype=int))
    essais = np.cumsum(np.asarray(essais_par_tirage, dtype=int))
    bornes = [bornes_clopper_pearson(int(s), int(e), confiance) for s, e in zip(succes, essais)]
    bornes_inf = np.array([b[0] for b in bornes])
    bornes_sup = np.array([b[1] for b in bornes])
    return succes / essais, bornes_inf, bornes_sup

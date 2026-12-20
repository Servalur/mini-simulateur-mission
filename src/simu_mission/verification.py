"""Vérification des exigences : un verdict argumenté pour chaque exigence.

Règle de décision à trois états :
- CONFORME     : la borne défavorable de l'intervalle respecte le seuil ;
- NON CONFORME : même la borne favorable viole le seuil ;
- INDÉTERMINÉ  : le seuil est à l'intérieur de l'intervalle. On ne peut pas conclure
                 avec la confiance demandée : il faut plus de tirages ou un système modifié.

La marge est mesurée depuis la borne défavorable : positive = marge disponible,
négative = manque.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from . import monte_carlo
from .monte_carlo import ResultatsMonteCarlo
from .scenario import Scenario
from .statistiques import (
    bornes_bootstrap,
    bornes_clopper_pearson,
    convergence_bootstrap,
    convergence_clopper_pearson,
)
from .systeme import Systeme

# Métriques calculées par la version 0.1 (attributs de ResultatTirage)
METRIQUES_CONNUES = {"revisite_moyenne_h", "trou_max_p95_h", "temps_reponse_moyen_h", "taux_acces_delai"}
METHODES_CONNUES = {"bootstrap", "clopper_pearson"}

CONFORME = "CONFORME"
NON_CONFORME = "NON CONFORME"
INDETERMINE = "INDÉTERMINÉ"


@dataclass(frozen=True)
class Exigence:
    """Une exigence mission vérifiable par le simulateur."""

    id: str
    libelle: str
    metrique: str
    sens: str          # "<=" ou ">="
    seuil: float
    unite: str
    confiance: float
    methode: str       # "bootstrap" ou "clopper_pearson"
    hypotheses: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Verdict:
    """Résultat de la vérification d'une exigence."""

    exigence: Exigence
    estimation: float
    borne_inf: float
    borne_sup: float
    statut: str
    marge: float


def charger_exigences(chemin: str | Path) -> list[Exigence]:
    """Lit et valide le fichier d'exigences YAML."""
    entrees = yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))
    exigences: list[Exigence] = []
    for e in entrees:
        exigence = Exigence(
            id=str(e["id"]),
            libelle=str(e["libelle"]),
            metrique=str(e["metrique"]),
            sens=str(e["sens"]),
            seuil=float(e["seuil"]),
            unite=str(e.get("unite", "")),
            confiance=float(e.get("confiance", 0.95)),
            methode=str(e.get("methode", "bootstrap")),
            hypotheses=tuple(e.get("hypotheses", [])),
        )
        # Contrôles de cohérence : une erreur de saisie doit bloquer, pas passer inaperçue
        if exigence.metrique not in METRIQUES_CONNUES:
            raise ValueError(f"{exigence.id} : métrique inconnue « {exigence.metrique} ».")
        if exigence.sens not in {"<=", ">="}:
            raise ValueError(f"{exigence.id} : le sens doit être « <= » ou « >= ».")
        if exigence.methode not in METHODES_CONNUES:
            raise ValueError(f"{exigence.id} : méthode inconnue « {exigence.methode} ».")
        if exigence.methode == "clopper_pearson" and exigence.metrique != "taux_acces_delai":
            raise ValueError(f"{exigence.id} : Clopper-Pearson ne s'applique qu'à une proportion.")
        if not 0.5 < exigence.confiance < 1.0:
            raise ValueError(f"{exigence.id} : la confiance doit être comprise entre 0,5 et 1.")
        exigences.append(exigence)
    return exigences


def decider(sens: str, seuil: float, borne_inf: float, borne_sup: float) -> tuple[str, float]:
    """Applique la règle de décision à trois états. Retourne (statut, marge)."""
    if sens == "<=":
        marge = seuil - borne_sup                # la borne défavorable est la borne haute
        if borne_sup <= seuil:
            return CONFORME, marge
        if borne_inf > seuil:
            return NON_CONFORME, marge
        return INDETERMINE, marge
    # sens ">="
    marge = borne_inf - seuil                    # la borne défavorable est la borne basse
    if borne_inf >= seuil:
        return CONFORME, marge
    if borne_sup < seuil:
        return NON_CONFORME, marge
    return INDETERMINE, marge


def evaluer(exigence: Exigence, resultats: ResultatsMonteCarlo, rng: np.random.Generator) -> Verdict:
    """Estime la métrique de l'exigence, son intervalle de confiance, et rend le verdict."""
    if exigence.methode == "clopper_pearson":
        # Proportion globale : tous les navires de tous les tirages sont des essais
        succes = sum(t.succes_acces_delai for t in resultats.tirages)
        essais = sum(t.nombre_navires for t in resultats.tirages)
        estimation = succes / essais
        borne_inf, borne_sup = bornes_clopper_pearson(succes, essais, exigence.confiance)
    else:
        estimation, borne_inf, borne_sup = bornes_bootstrap(
            resultats.valeurs(exigence.metrique), exigence.confiance, rng=rng
        )

    statut, marge = decider(exigence.sens, exigence.seuil, borne_inf, borne_sup)
    return Verdict(exigence, estimation, borne_inf, borne_sup, statut, marge)


def verifier_architecture(
    scenario: Scenario,
    systeme: Systeme,
    exigences: list[Exigence],
    afficher_progression: bool = False,
) -> tuple[ResultatsMonteCarlo, list[Verdict]]:
    """Simule une architecture puis rend un verdict pour chaque exigence.

    C'est la séquence de calcul commune à la ligne de commande (cli.py) et à
    l'interface web (api.py) : à configuration et graine égales, les deux
    affichent donc exactement les mêmes verdicts.

    Paramètres
    ----------
    scenario : le besoin (dont le nombre de tirages et la graine)
    systeme : l'architecture évaluée
    exigences : exigences à vérifier, dans l'ordre du fichier
    afficher_progression : affiche l'avancement des tirages dans la console

    Retourne
    --------
    (resultats, verdicts) : résultats Monte Carlo bruts et un verdict par exigence.
    """
    resultats = monte_carlo.executer(scenario, systeme, afficher_progression=afficher_progression)

    # Le bootstrap utilise un générateur initialisé par la graine du scénario, et les
    # exigences sont évaluées dans l'ordre du fichier : le résultat est reproductible.
    rng_stats = np.random.default_rng(scenario.graine)
    verdicts = [evaluer(e, resultats, rng_stats) for e in exigences]
    return resultats, verdicts


# Rééchantillonnages bootstrap par point de la courbe de convergence. Plus faible que
# pour le verdict (5 000) car la courbe compte un point par tirage ; le dernier point,
# lui, est remplacé par le verdict exact (voir convergence_exigence).
N_REECHANTILLONS_CONVERGENCE = 1000


@dataclass(frozen=True)
class Convergence:
    """Évolution de l'estimation et de l'intervalle d'une exigence avec le nombre de tirages.

    Chaque tableau a un élément par tirage : l'élément k correspond aux k + 1 premiers tirages.
    Les bornes valent NaN quand elles ne sont pas calculables (bootstrap sur un seul tirage).
    """

    exigence: Exigence
    estimations: np.ndarray
    bornes_inf: np.ndarray
    bornes_sup: np.ndarray


def convergence_exigence(
    exigence: Exigence,
    resultats: ResultatsMonteCarlo,
    verdict: Verdict,
    rng: np.random.Generator,
) -> Convergence:
    """Courbe de convergence d'une exigence, avec la même méthode que son verdict.

    Paramètres
    ----------
    exigence : exigence étudiée
    resultats : résultats Monte Carlo de l'étude
    verdict : verdict final de l'exigence (sur tous les tirages)
    rng : générateur dédié à la courbe, distinct de celui du verdict pour ne pas
        modifier les verdicts

    Retourne
    --------
    La Convergence. Son dernier point est exactement le verdict : la courbe aboutit
    à la valeur affichée sur la carte de l'exigence.
    """
    if exigence.methode == "clopper_pearson":
        estimations, bornes_inf, bornes_sup = convergence_clopper_pearson(
            np.array([t.succes_acces_delai for t in resultats.tirages]),
            np.array([t.nombre_navires for t in resultats.tirages]),
            exigence.confiance,
        )
    else:
        estimations, bornes_inf, bornes_sup = convergence_bootstrap(
            resultats.valeurs(exigence.metrique), exigence.confiance, N_REECHANTILLONS_CONVERGENCE, rng
        )
    # Dernier point = verdict exact (5 000 rééchantillons), pour éviter un léger écart visuel
    estimations[-1], bornes_inf[-1], bornes_sup[-1] = verdict.estimation, verdict.borne_inf, verdict.borne_sup
    return Convergence(exigence, estimations, bornes_inf, bornes_sup)

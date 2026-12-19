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

from .monte_carlo import ResultatsMonteCarlo
from .statistiques import bornes_bootstrap, bornes_clopper_pearson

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

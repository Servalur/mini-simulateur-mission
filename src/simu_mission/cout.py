"""Coût d'une constellation : un ordre de grandeur fictif pour comparer des architectures.

Sans coût, la meilleure constellation serait toujours la plus grande. Avec un coût, la
question devient celle d'une vraie étude de compromis : quelle est la constellation la moins
chère qui respecte toutes les exigences ?

Modèle (hypothèse H-016, montants inventés, voir config/couts.yaml) :
- chaque satellite a un prix, qui augmente avec l'altitude (il faut une antenne plus sensible
  et une fusée plus puissante) ;
- chaque plan orbital demande son propre lancement, car changer de plan une fois en orbite
  coûterait trop de carburant.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class BaremeCouts:
    """Prix unitaires, en millions d'euros fictifs (M€).

    satellite_meur : prix d'un satellite à l'altitude de référence
    altitude_reference_km : altitude à laquelle ce prix s'applique
    surcout_par_100_km : hausse relative du prix d'un satellite par tranche de 100 km (0,1 = 10 %)
    lancement_par_plan_meur : prix du lancement de chaque plan orbital
    """

    satellite_meur: float
    altitude_reference_km: float
    surcout_par_100_km: float
    lancement_par_plan_meur: float


@dataclass(frozen=True)
class Cout:
    """Coût d'une constellation (M€ fictifs), et ses deux composantes."""

    satellites_meur: float
    lancements_meur: float

    @property
    def total_meur(self) -> float:
        """Coût total (M€ fictifs)."""
        return self.satellites_meur + self.lancements_meur


def charger_bareme(chemin: str | Path) -> BaremeCouts:
    """Lit le barème YAML. Lève ValueError si un prix est négatif."""
    donnees = yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))
    bareme = BaremeCouts(**{nom: float(donnees[nom]) for nom in BaremeCouts.__dataclass_fields__})
    if min(bareme.satellite_meur, bareme.surcout_par_100_km, bareme.lancement_par_plan_meur) < 0:
        raise ValueError("Les coûts doivent être positifs.")
    return bareme


def cout_constellation(
    bareme: BaremeCouts, nombre_satellites: int, nombre_plans: int, altitude_km: float
) -> Cout:
    """Coût d'une constellation.

    Exemple avec 10 M€ par satellite à 400 km, +10 % par 100 km et 15 M€ par lancement :
    12 satellites sur 4 plans à 500 km → 12 × 11 + 4 × 15 = 192 M€.
    """
    hausse = bareme.surcout_par_100_km * (altitude_km - bareme.altitude_reference_km) / 100.0
    return Cout(
        satellites_meur=nombre_satellites * bareme.satellite_meur * (1.0 + hausse),
        lancements_meur=nombre_plans * bareme.lancement_par_plan_meur,
    )

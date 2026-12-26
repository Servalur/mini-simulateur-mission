"""Boucle Monte Carlo : répète le scénario avec des tirages aléatoires indépendants.

Ce qui varie d'un tirage à l'autre :
- la date de début, donc l'orientation de la Terre sous la constellation ;
- le nombre de navires et leurs positions dans la zone ;
- l'instant d'intérêt de chaque navire pour le cas d'usage « vu dans le délai » ;
- en option : la route de chaque navire, les pannes de satellites et les passages ratés.

Chaque option a son propre générateur aléatoire, dérivé de la graine du tirage. L'activer ne
change donc ni la date, ni les positions de départ, ni les instants d'intérêt : on compare
bien la même semaine avec et sans l'option.

Reproductibilité : chaque tirage reçoit sa propre graine, dérivée de la graine
maîtresse par numpy.random.SeedSequence. Un tirage isolé peut donc être rejoué
à l'identique (par exemple pour analyser un cas défavorable), sans relancer toute l'étude.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from .imprevus import Imprevus
from .navires import Route, positions_flotte, tirer_routes
from .orbitographie import PositionsTerrestres, positions_inertielles_constellation
from .revisite import acces_dans_delai, metriques_point
from .scenario import Scenario, tirer_date_debut, tirer_nombre_navires, tirer_points_uniformes
from .systeme import Systeme
from .visibilite import matrice_visibilite


# Numéros des générateurs dérivés de la graine d'un tirage, un par option
FLUX_MOUVEMENTS = 1
FLUX_IMPREVUS = 2


@dataclass(frozen=True)
class ResultatTirage:
    """Métriques agrégées sur la zone pour un tirage.

    revisite_moyenne_h : moyenne, sur les navires, de leur intervalle de revisite moyen
    trou_max_p95_h : 95e centile, sur les navires, de leur trou de couverture maximal
    temps_reponse_moyen_h : moyenne, sur les navires, de leur temps de réponse moyen
    taux_acces_delai : part des navires vus dans le délai utile
    succes_acces_delai : nombre de navires vus dans le délai (pour Clopper-Pearson)
    """

    indice: int
    graine: int
    date_debut: datetime
    nombre_navires: int
    revisite_moyenne_h: float
    trou_max_p95_h: float
    temps_reponse_moyen_h: float
    taux_acces_delai: float
    succes_acces_delai: int


@dataclass
class ResultatsMonteCarlo:
    """Ensemble des résultats d'une étude.

    tirages : un résultat agrégé par tirage
    lat_navires, lon_navires, revisite_navires_h, trou_max_navires_h :
        données par navire, tous tirages confondus (pour la carte et l'analyse fine)
    """

    tirages: list[ResultatTirage]
    lat_navires: np.ndarray
    lon_navires: np.ndarray
    revisite_navires_h: np.ndarray
    trou_max_navires_h: np.ndarray

    def valeurs(self, metrique: str) -> np.ndarray:
        """Valeurs d'une métrique pour chaque tirage, tableau (n_tirages,)."""
        return np.array([getattr(t, metrique) for t in self.tirages], dtype=float)


@dataclass(frozen=True)
class ConditionsTirage:
    """Conditions aléatoires d'un tirage : ce que le hasard fixe avant tout calcul.

    rng : générateur du tirage, à réutiliser pour la suite du tirage (instants d'intérêt
        du cas d'usage) afin de garder exactement la même suite de nombres aléatoires
    date_debut : date de début de la fenêtre simulée (UTC)
    lat_deg, lon_deg : positions initiales des navires (degrés), tableaux (N,)
    routes : route de chaque navire, ou None si les navires sont immobiles
    """

    rng: np.random.Generator
    date_debut: datetime
    lat_deg: np.ndarray
    lon_deg: np.ndarray
    routes: list[Route] | None = None

    @property
    def nombre_navires(self) -> int:
        """Nombre de navires présents dans la zone pour ce tirage."""
        return int(self.lat_deg.size)

    def positions(self, t_s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Positions des navires (degrés) : (N,) s'ils sont immobiles, (N, T) sinon."""
        if self.routes is None:
            return self.lat_deg, self.lon_deg
        return positions_flotte(self.routes, t_s)


def graines_tirages(scenario: Scenario) -> np.ndarray:
    """Graines des tirages, dérivées de la graine maîtresse par SeedSequence.

    Propriété utile : la graine du tirage k ne dépend pas du nombre total de tirages.
    Les premiers tirages d'une étude à 20 tirages sont donc ceux d'une étude à 200.

    Retourne
    --------
    Tableau (n_tirages,) d'entiers.
    """
    return np.random.SeedSequence(scenario.graine).generate_state(scenario.n_tirages)


def tirer_conditions(scenario: Scenario, graine: int) -> ConditionsTirage:
    """Tire la date de début, le nombre et les positions des navires d'un tirage, et leurs routes.

    L'ordre des tirages (date, nombre, positions) ne doit pas changer : il fixe la suite
    des nombres aléatoires, donc la reproductibilité des résultats publiés.

    Paramètres
    ----------
    scenario : scénario évalué
    graine : graine propre au tirage (voir graines_tirages)
    """
    rng = np.random.default_rng(int(graine))
    date_debut = tirer_date_debut(scenario, rng)
    nombre = tirer_nombre_navires(scenario, rng)
    lat, lon = tirer_points_uniformes(scenario.zone, nombre, rng)
    routes = None
    if scenario.navires_mobiles:
        routes = tirer_routes(
            scenario.zone, lat, lon, scenario.duree_h * 3600.0,
            scenario.vitesse_min_noeuds, scenario.vitesse_max_noeuds,
            np.random.default_rng([int(graine), FLUX_MOUVEMENTS]),
        )
    return ConditionsTirage(rng=rng, date_debut=date_debut, lat_deg=lat, lon_deg=lon, routes=routes)


def tirer_imprevus(scenario: Scenario, systeme: Systeme, graine: int) -> Imprevus | None:
    """Tire les pannes et les passages ratés d'un tirage, ou None si l'option est désactivée."""
    if not scenario.imprevus:
        return None
    return Imprevus(
        np.random.default_rng([int(graine), FLUX_IMPREVUS]), len(systeme.orbites),
        scenario.probabilite_panne_satellite, scenario.probabilite_detection_passage,
    )


def executer(scenario: Scenario, systeme: Systeme, afficher_progression: bool = True) -> ResultatsMonteCarlo:
    """Exécute l'ensemble des tirages Monte Carlo et rassemble les résultats.

    Paramètres
    ----------
    scenario : le besoin (zone, navires, période, délai, nombre de tirages, graine)
    systeme : l'architecture évaluée (constellation, capteur)
    afficher_progression : affiche « tirage k/n » tous les 10 % (ligne de commande)
    """
    t_s = scenario.instants_s()

    # Les positions inertielles ne dépendent pas de la date : calculées une seule fois
    positions_inertielles = positions_inertielles_constellation(systeme.orbites, t_s)

    tirages: list[ResultatTirage] = []
    lat_all, lon_all, revisite_all, trou_all = [], [], [], []

    for indice, graine in enumerate(graines_tirages(scenario)):
        # 1) Tirages du scénario : date de début, nombre, positions (et routes) des navires
        conditions = tirer_conditions(scenario, int(graine))
        rng = conditions.rng
        date_debut = conditions.date_debut
        nombre = conditions.nombre_navires
        lat, lon = conditions.positions(t_s)

        # 2) Orbitographie : la constellation tourne avec la Terre à partir de cette date
        positions_terrestres = PositionsTerrestres(positions_inertielles, date_debut, t_s)

        # 3) Visibilité de chaque navire par au moins un satellite (N, T), imprévus compris
        visible = matrice_visibilite(
            positions_terrestres, lat, lon, systeme.masque_elevation_deg, systeme.demi_angle_champ_deg,
            tirer_imprevus(scenario, systeme, int(graine)),
        )

        # 4) Métriques par navire, puis agrégation sur la zone
        metriques = [metriques_point(v, scenario.pas_s) for v in visible]
        revisites = np.array([m.revisite_moyenne_h for m in metriques])
        trous = np.array([m.trou_max_h for m in metriques])
        reponses = np.array([m.temps_reponse_moyen_h for m in metriques])
        succes = sum(acces_dans_delai(v, scenario.pas_s, scenario.delai_acces_h, rng) for v in visible)

        tirages.append(
            ResultatTirage(
                indice=indice,
                graine=int(graine),
                date_debut=date_debut,
                nombre_navires=nombre,
                revisite_moyenne_h=float(revisites.mean()),
                trou_max_p95_h=float(np.percentile(trous, 95)),
                temps_reponse_moyen_h=float(reponses.mean()),
                taux_acces_delai=succes / nombre,
                succes_acces_delai=int(succes),
            )
        )
        lat_all.append(conditions.lat_deg)      # position de départ si le navire bouge
        lon_all.append(conditions.lon_deg)
        revisite_all.append(revisites)
        trou_all.append(trous)

        # Affichage de la progression tous les 10 %
        if afficher_progression and (indice + 1) % max(1, scenario.n_tirages // 10) == 0:
            print(f"  tirage {indice + 1}/{scenario.n_tirages}")

    return ResultatsMonteCarlo(
        tirages=tirages,
        lat_navires=np.concatenate(lat_all),
        lon_navires=np.concatenate(lon_all),
        revisite_navires_h=np.concatenate(revisite_all),
        trou_max_navires_h=np.concatenate(trou_all),
    )

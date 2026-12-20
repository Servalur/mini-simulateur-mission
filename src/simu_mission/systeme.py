"""Système évalué : constellation et capteur, chargés depuis un fichier YAML.

Le système est volontairement séparé du scénario : on peut ainsi confronter
plusieurs architectures (nombre de satellites, altitude…) au même besoin
et aux mêmes exigences, ce qui est la base d'une étude de compromis.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from .orbitographie import OrbiteCirculaire, constellation_walker, inclinaison_heliosynchrone


@dataclass
class Systeme:
    """Description du système évalué.

    Attributs
    ---------
    nom : identifiant court de l'architecture
    orbites : liste des orbites de la constellation
    masque_elevation_deg : élévation minimale du satellite vue depuis le navire
    demi_angle_champ_deg : demi-angle du champ de l'antenne autour du nadir (None = non limitant)
    resume : description lisible pour le rapport (ex. « Walker 12/3/1, 520 km, i = 97,46° »)
    hypotheses : identifiants des hypothèses du registre sur lesquelles repose cette description
    """

    nom: str
    orbites: list[OrbiteCirculaire]
    masque_elevation_deg: float
    demi_angle_champ_deg: float | None
    resume: str
    hypotheses: list[str] = field(default_factory=list)


def charger_systeme(chemin: str | Path) -> Systeme:
    """Lit un fichier système YAML et construit la constellation correspondante.

    Paramètres
    ----------
    chemin : chemin du fichier config/systeme_*.yaml

    Retourne
    --------
    Le Systeme décrit par le fichier (voir construire_systeme).
    """
    donnees = yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))
    return construire_systeme(donnees)


def construire_systeme(parametres: dict) -> Systeme:
    """Construit un Systeme à partir d'un dictionnaire de même structure que le fichier YAML.

    Cette fonction est le point d'entrée commun du chargement YAML (charger_systeme)
    et de l'interface web (api.py) : les deux passent par exactement le même code,
    ce qui garantit qu'une architecture donne les mêmes résultats quelle que soit
    la façon dont on la décrit.

    Paramètres
    ----------
    parametres : dictionnaire avec les clés
        nom : identifiant court de l'architecture
        constellation : {type: "walker", altitude_km, inclinaison_deg (degrés ou
            "heliosynchrone"), nombre_satellites, nombre_plans, phasage,
            etalement_raan_deg (360 par défaut), raan_origine_deg (0 par défaut)}
        capteur : {masque_elevation_deg, demi_angle_champ_deg (None = non limitant)}
        hypotheses : liste facultative d'identifiants du registre

    Retourne
    --------
    Le Systeme correspondant. Lève ValueError si la constellation est incohérente
    (type inconnu, t non multiple de p, phasage hors de [0, p[…).
    """
    donnees = parametres
    c = donnees["constellation"]
    if c.get("type") != "walker":
        raise ValueError("Seules les constellations de type « walker » sont prises en charge en version 0.1.")

    altitude_m = float(c["altitude_km"]) * 1e3

    # Inclinaison : valeur numérique, ou mot-clé « heliosynchrone » pour la calculer
    inclinaison = c["inclinaison_deg"]
    if isinstance(inclinaison, str) and inclinaison.strip().lower() == "heliosynchrone":
        inclinaison_rad = inclinaison_heliosynchrone(altitude_m)
    else:
        inclinaison_rad = float(np.radians(float(inclinaison)))

    orbites = constellation_walker(
        altitude_m=altitude_m,
        inclinaison_rad=inclinaison_rad,
        nombre_satellites=int(c["nombre_satellites"]),
        nombre_plans=int(c["nombre_plans"]),
        phasage=int(c["phasage"]),
        etalement_raan_deg=float(c.get("etalement_raan_deg", 360.0)),
        raan_origine_deg=float(c.get("raan_origine_deg", 0.0)),
    )

    capteur = donnees["capteur"]
    demi_angle = capteur.get("demi_angle_champ_deg")

    # Libellé du motif : 360° = Walker delta, 180° = Walker étoile (plans quasi polaires)
    etalement = float(c.get("etalement_raan_deg", 360.0))
    motif = {360.0: "Walker delta", 180.0: "Walker étoile"}.get(etalement, f"étalement {etalement:g}°")
    champ = "champ non limitant" if demi_angle is None else f"champ ±{float(demi_angle):g}°"
    inclinaison_texte = f"{np.degrees(inclinaison_rad):.2f}".replace(".", ",")  # virgule décimale
    # Format « :g » : 520.0 s'affiche « 520 », comme quand la valeur vient d'un fichier YAML
    resume = (
        f"{motif} {c['nombre_satellites']}/{c['nombre_plans']}/{c['phasage']}, "
        f"{float(c['altitude_km']):g} km, i = {inclinaison_texte}°, "
        f"masque {float(capteur['masque_elevation_deg']):g}°, {champ}"
    )

    return Systeme(
        nom=str(donnees["nom"]),
        orbites=orbites,
        masque_elevation_deg=float(capteur["masque_elevation_deg"]),
        demi_angle_champ_deg=None if demi_angle is None else float(demi_angle),
        resume=resume,
        hypotheses=list(donnees.get("hypotheses", [])),
    )

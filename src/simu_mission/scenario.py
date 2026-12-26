"""Scénario : le besoin utilisateur traduit en données exécutables.

Contenu en version 0.1 :
- une zone d'intérêt (polygone GeoJSON) ;
- un nombre de navires, placés au hasard dans la zone à chaque tirage ;
- une fenêtre de simulation dont la date de début est tirée au hasard ;
- le délai utile du cas d'usage ;
- deux options, désactivées par défaut : navires en mouvement, imprévus (pannes, passages ratés) ;
- les paramètres de la boucle Monte Carlo (nombre de tirages, pas de temps, graine).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import shapely
import yaml
from shapely.geometry import shape
from shapely.ops import unary_union


@dataclass
class Scenario:
    """Description complète d'un scénario.

    Attributs
    ---------
    nom, version, description : identification du scénario
    zone : géométrie shapely de la zone d'intérêt (coordonnées longitude, latitude)
    nombre_navires_min, nombre_navires_max : bornes du nombre de navires par tirage
    debut_min, debut_max : intervalle de tirage de la date de début (UTC)
    duree_h : durée de la fenêtre simulée (h)
    delai_acces_h : délai utile du cas d'usage (h)
    n_tirages : nombre de tirages Monte Carlo
    pas_s : pas de temps de la simulation (s)
    graine : graine aléatoire maîtresse, garante de la reproductibilité
    hypotheses : identifiants des hypothèses du registre utilisées par ce scénario
    navires_mobiles : les navires se déplacent-ils ? (voir navires.py)
    vitesse_min_noeuds, vitesse_max_noeuds : bornes de leur vitesse (nœuds)
    imprevus : pannes de satellites et passages ratés sont-ils simulés ? (voir imprevus.py)
    probabilite_panne_satellite : probabilité qu'un satellite soit en panne pendant un tirage
    probabilite_detection_passage : probabilité de repérer un navire à chaque passage
    """

    nom: str
    version: str
    description: str
    zone: shapely.Geometry
    nombre_navires_min: int
    nombre_navires_max: int
    debut_min: datetime
    debut_max: datetime
    duree_h: float
    delai_acces_h: float
    n_tirages: int
    pas_s: float
    graine: int
    hypotheses: list[str] = field(default_factory=list)
    navires_mobiles: bool = False
    vitesse_min_noeuds: float = 2.0
    vitesse_max_noeuds: float = 12.0
    imprevus: bool = False
    probabilite_panne_satellite: float = 0.0
    probabilite_detection_passage: float = 1.0

    def instants_s(self) -> np.ndarray:
        """Instants de calcul (s depuis le début de la fenêtre), bornes incluses."""
        nombre_pas = int(round(self.duree_h * 3600.0 / self.pas_s))
        return np.arange(nombre_pas + 1) * self.pas_s


# ---------------------------------------------------------------------------
# Chargement
# ---------------------------------------------------------------------------
def _lire_date_utc(texte: str) -> datetime:
    """Convertit une date ISO 8601 (avec « Z » final accepté) en datetime UTC."""
    return datetime.fromisoformat(texte.replace("Z", "+00:00"))


def charger_zone(chemin_geojson: str | Path) -> shapely.Geometry:
    """Lit un fichier GeoJSON et fusionne ses polygones en une seule géométrie."""
    donnees = json.loads(Path(chemin_geojson).read_text(encoding="utf-8"))
    geometries = [shape(feature["geometry"]) for feature in donnees["features"]]
    zone = unary_union(geometries)
    shapely.prepare(zone)  # accélère les tests « point dans polygone » répétés
    return zone


def charger_scenario(chemin: str | Path) -> Scenario:
    """Lit un fichier scénario YAML. Les chemins qu'il contient sont relatifs à ce fichier."""
    chemin = Path(chemin)
    d = yaml.safe_load(chemin.read_text(encoding="utf-8"))

    nombre = d["navires"]["nombre"]
    n_min, n_max = (int(nombre), int(nombre)) if isinstance(nombre, (int, float)) else map(int, nombre)
    if not 1 <= n_min <= n_max:
        raise ValueError("Le nombre de navires doit vérifier 1 <= min <= max.")

    debut_min, debut_max = (_lire_date_utc(x) for x in d["periode"]["debut_entre"])
    if debut_max < debut_min:
        raise ValueError("L'intervalle de dates de début est inversé.")

    # Options facultatives : un fichier qui ne les décrit pas garde les valeurs par défaut (tout désactivé)
    mouvement = d["navires"].get("mouvement", {})
    vitesse_min, vitesse_max = map(float, mouvement.get("vitesse_noeuds", [2.0, 12.0]))
    imprevus = d.get("imprevus", {})

    scenario = Scenario(
        nom=str(d["nom"]),
        version=str(d.get("version", "")),
        description=str(d.get("description", "")).strip(),
        zone=charger_zone(chemin.parent / d["zone"]["fichier"]),
        nombre_navires_min=n_min,
        nombre_navires_max=n_max,
        debut_min=debut_min,
        debut_max=debut_max,
        duree_h=float(d["periode"]["duree_h"]),
        delai_acces_h=float(d["cas_usage"]["delai_acces_h"]),
        n_tirages=int(d["simulation"]["n_tirages"]),
        pas_s=float(d["simulation"]["pas_s"]),
        graine=int(d["simulation"]["graine"]),
        hypotheses=list(d.get("hypotheses", [])),
        navires_mobiles=bool(mouvement.get("actif", False)),
        vitesse_min_noeuds=vitesse_min,
        vitesse_max_noeuds=vitesse_max,
        imprevus=bool(imprevus.get("actif", False)),
        probabilite_panne_satellite=float(imprevus.get("probabilite_panne_satellite", 0.0)),
        probabilite_detection_passage=float(imprevus.get("probabilite_detection_passage", 1.0)),
    )
    verifier_parametres_simulation(scenario)
    return scenario


def verifier_parametres_simulation(scenario: Scenario) -> None:
    """Contrôle la cohérence des paramètres de simulation. Lève ValueError en cas d'erreur.

    Contrôles :
    - le délai utile est strictement positif et plus court que la fenêtre simulée ;
    - le pas de temps est strictement positif ;
    - au moins deux tirages (le bootstrap en a besoin pour estimer une incertitude) ;
    - les vitesses sont positives et ordonnées, les probabilités comprises entre 0 et 1.
    """
    if not 0 < scenario.delai_acces_h < scenario.duree_h:
        raise ValueError("Le délai d'accès doit être positif et plus court que la fenêtre simulée.")
    if scenario.pas_s <= 0:
        raise ValueError("Le pas de temps doit être strictement positif.")
    if scenario.n_tirages < 2:
        raise ValueError("Il faut au moins deux tirages Monte Carlo.")
    if not 0 < scenario.vitesse_min_noeuds <= scenario.vitesse_max_noeuds:
        raise ValueError("Les vitesses des navires doivent vérifier 0 < min <= max.")
    for probabilite in (scenario.probabilite_panne_satellite, scenario.probabilite_detection_passage):
        if not 0.0 <= probabilite <= 1.0:
            raise ValueError("Une probabilité doit être comprise entre 0 et 1.")


def adapter_scenario(
    scenario: Scenario,
    n_tirages: int | None = None,
    graine: int | None = None,
    delai_acces_h: float | None = None,
    navires_mobiles: bool | None = None,
    imprevus: bool | None = None,
) -> Scenario:
    """Copie du scénario avec certains paramètres remplacés (None = valeur du fichier gardée).

    Utilisée par la ligne de commande (--tirages, --graine, --navires-mobiles, --imprevus) et
    par l'interface web (curseurs et cases à cocher) : les mêmes contrôles s'appliquent partout.

    Paramètres
    ----------
    scenario : scénario chargé depuis le fichier YAML
    n_tirages : nombre de tirages Monte Carlo
    graine : graine aléatoire maîtresse
    delai_acces_h : délai utile du cas d'usage (h)
    navires_mobiles : fait bouger les navires pendant la fenêtre simulée
    imprevus : simule les pannes de satellites et les passages ratés

    Retourne
    --------
    Un nouveau Scenario (l'original n'est pas modifié).
    """
    remplacements = {
        nom: valeur
        for nom, valeur in {
            "n_tirages": n_tirages, "graine": graine, "delai_acces_h": delai_acces_h,
            "navires_mobiles": navires_mobiles, "imprevus": imprevus,
        }.items()
        if valeur is not None
    }
    nouveau = replace(scenario, **remplacements)
    verifier_parametres_simulation(nouveau)
    return nouveau


# ---------------------------------------------------------------------------
# Tirages aléatoires
# ---------------------------------------------------------------------------
def tirer_points_uniformes(zone: shapely.Geometry, n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Tire n points uniformément répartis EN SURFACE dans la zone.

    Méthode : tirage par rejet dans le rectangle englobant.
    Point clé : on tire sin(latitude) uniformément, et non la latitude elle-même.
    Une grille ou un tirage uniforme en latitude surreprésenterait les hautes
    latitudes (les mailles y sont plus petites) et biaiserait la couverture.

    Retourne
    --------
    (latitudes, longitudes) en degrés, deux tableaux de taille n.
    """
    lon_min, lat_min, lon_max, lat_max = zone.bounds
    sin_min, sin_max = np.sin(np.radians(lat_min)), np.sin(np.radians(lat_max))

    lats: list[np.ndarray] = []
    lons: list[np.ndarray] = []
    total = 0
    while total < n:
        taille_lot = max(4 * n, 1000)  # on tire large pour limiter le nombre de boucles
        lon = rng.uniform(lon_min, lon_max, size=taille_lot)
        lat = np.degrees(np.arcsin(rng.uniform(sin_min, sin_max, size=taille_lot)))
        dedans = shapely.contains_xy(zone, lon, lat)  # garde seulement les points dans la zone
        lats.append(lat[dedans])
        lons.append(lon[dedans])
        total += int(dedans.sum())

    return np.concatenate(lats)[:n], np.concatenate(lons)[:n]


def tirer_date_debut(scenario: Scenario, rng: np.random.Generator) -> datetime:
    """Tire uniformément la date de début de la fenêtre dans l'intervalle du scénario."""
    etendue_s = (scenario.debut_max - scenario.debut_min).total_seconds()
    return scenario.debut_min + timedelta(seconds=float(rng.uniform(0.0, etendue_s)))


def tirer_nombre_navires(scenario: Scenario, rng: np.random.Generator) -> int:
    """Tire uniformément le nombre de navires présents dans la zone (bornes incluses)."""
    return int(rng.integers(scenario.nombre_navires_min, scenario.nombre_navires_max + 1))

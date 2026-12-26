"""API web du simulateur (FastAPI) : la porte d'entrée de l'interface graphique.

Rôle : recevoir les paramètres d'une architecture, appeler le paquet simu_mission
et renvoyer ses résultats en JSON. Aucun calcul de physique ou de statistique n'est
fait ici (règle de conception n° 1) : ce module ne fait que traduire.

Points d'entrée :
    GET  /api/sante           le service répond-il ?
    GET  /api/configurations  scénario, architectures d'exemple, exigences, hypothèses, bornes
    POST /api/simuler         architecture → verdicts, valeurs par tirage, convergence
    POST /api/animation       architecture → trajectoires, navires et accès sur une semaine
    GET  /                    page web (dossier web/)

Lancement en local :
    uvicorn simu_mission.api:app --port 8030
Derrière un proxy HTTPS, ajouter « --proxy-headers --forwarded-allow-ips 127.0.0.1 » :
sans cela, tous les visiteurs auraient l'adresse du proxy et partageraient la même limite.

Protection du serveur (site public, machine modeste), voir aussi protection.py :
- l'API n'accepte que des nombres bornés et validés : impossible de lui faire exécuter
  autre chose que les calculs du simulateur ;
- budget par demande (satellites × tirages) et enveloppe de calcul par visiteur ;
- un seul calcul à la fois, file d'attente courte, refus immédiat au-delà ;
- cache des réponses : même configuration et même graine = même résultat (reproductibilité),
  et les architectures d'exemple sont calculées dès le démarrage ;
- requêtes de taille bornée, en-têtes de sécurité, documentation automatique désactivée.
"""

from __future__ import annotations

import json
import math
import mimetypes
import os
import threading
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

from . import __version__
from .animation import TAILLE_CASE_DEG, calculer_animation
from .cout import charger_bareme, cout_constellation
from .empreinte import empreinte_configuration
from .protection import CacheBorne, FileDeCalcul, LimiteDepassee, LimiteurParVisiteur, ServeurOccupe
from .registre import charger_registre
from .scenario import Scenario, adapter_scenario, charger_scenario
from .systeme import Systeme, construire_systeme
from .verification import Exigence, charger_exigences, convergence_exigence, verifier_architecture

# ---------------------------------------------------------------------------
# Emplacements des fichiers
# ---------------------------------------------------------------------------
# Dossier de configuration : variable d'environnement SIMU_MISSION_CONFIG, sinon le
# dossier config/ à la racine du dépôt (cas d'une installation « pip install -e . »)
DOSSIER_CONFIG = Path(os.environ.get("SIMU_MISSION_CONFIG", Path(__file__).resolve().parents[2] / "config"))
FICHIER_SCENARIO = "scenario_peche_illegale.yaml"
FICHIER_EXIGENCES = "exigences.yaml"
FICHIER_HYPOTHESES = "hypotheses.yaml"
FICHIER_COUTS = "couts.yaml"
DOSSIER_WEB = Path(__file__).resolve().parent / "web"   # page statique de l'interface

# ---------------------------------------------------------------------------
# Bornes des paramètres acceptés (choix d'interface, pas des constantes physiques)
# ---------------------------------------------------------------------------
BORNES = {
    "nombre_satellites": (1, 48),
    "nombre_plans": (1, 12),
    "altitude_km": (400.0, 1200.0),
    "inclinaison_deg": (0.0, 180.0),
    "masque_elevation_deg": (0.0, 45.0),
    "demi_angle_champ_deg": (10.0, 70.0),
    "delai_acces_h": (0.5, 24.0),
    "n_tirages": (2, 200),
}
TIRAGES_PAR_DEFAUT = 20           # 20 tirages : environ une seconde de calcul
# Budget de calcul d'une demande : le temps de calcul croît comme satellites × tirages.
# 4 800 = 24 satellites × 200 tirages, soit 5 à 20 secondes de calcul.
BUDGET_SATELLITES_TIRAGES = 4800
TAILLE_MIN_COMPRESSION_OCTETS = 1000   # les réponses plus petites ne gagnent rien à être compressées

# ---------------------------------------------------------------------------
# Protection du serveur (choix d'exploitation, voir protection.py)
# ---------------------------------------------------------------------------
TAILLE_CACHE = 32                 # réponses gardées en mémoire, par point d'entrée (1 à 2 Mo chacune)
ATTENTE_MAX = 3                   # demandes qui peuvent attendre pendant qu'un calcul tourne
DELAI_ATTENTE_CALCUL_S = 90.0     # au-delà, une demande en attente abandonne (erreur 503)
FENETRE_LIMITE_S = 600.0          # fenêtre glissante des enveloppes par visiteur : 10 min
# Enveloppe de simulation par visiteur et par fenêtre, en satellites × tirages :
# 12 000 = 50 simulations par défaut (12 × 20) ou 2,5 simulations au maximum (24 × 200),
# soit au pire un cinquième d'un cœur de processeur pour un même visiteur.
ENVELOPPE_SIMULATION = 12_000
ANIMATIONS_PAR_FENETRE = 60       # animations (calcul de 0,2 s environ) par visiteur et par fenêtre
TAILLE_MAX_REQUETE_OCTETS = 10_000   # les paramètres tiennent en quelques centaines d'octets
# Hypothèses du registre qui portent sur la modélisation du système (comme les fichiers d'exemple)
HYPOTHESES_SYSTEME = ["H-001", "H-002", "H-003", "H-016"]
# Les deux motifs Walker proposés : étalement des plans en ascension droite
MOTIFS = {360.0: "walker", 180.0: "etoile"}



# ---------------------------------------------------------------------------
# Paramètres reçus de l'interface (validés automatiquement par pydantic)
# ---------------------------------------------------------------------------
class ParametresArchitecture(BaseModel):
    """Paramètres d'une architecture Walker et de son capteur, tels que réglés dans l'interface."""

    nombre_satellites: int = Field(12, ge=BORNES["nombre_satellites"][0], le=BORNES["nombre_satellites"][1])
    nombre_plans: int = Field(4, ge=BORNES["nombre_plans"][0], le=BORNES["nombre_plans"][1])
    phasage: int = Field(1, ge=0)
    etalement_raan_deg: Literal[180, 360] = 360
    altitude_km: float = Field(520.0, ge=BORNES["altitude_km"][0], le=BORNES["altitude_km"][1])
    inclinaison: Literal["heliosynchrone"] | float = "heliosynchrone"
    masque_elevation_deg: float = Field(
        10.0, ge=BORNES["masque_elevation_deg"][0], le=BORNES["masque_elevation_deg"][1]
    )
    # None = champ non limitant
    demi_angle_champ_deg: float | None = Field(
        50.0, ge=BORNES["demi_angle_champ_deg"][0], le=BORNES["demi_angle_champ_deg"][1]
    )

    @field_validator("inclinaison")
    @classmethod
    def inclinaison_dans_les_bornes(cls, valeur):
        """Une inclinaison numérique doit être comprise entre 0° et 180°."""
        if not isinstance(valeur, str):
            minimum, maximum = BORNES["inclinaison_deg"]
            if not minimum <= valeur <= maximum:
                raise ValueError(f"l'inclinaison doit être comprise entre {minimum:g}° et {maximum:g}°")
        return valeur

    @model_validator(mode="after")
    def walker_coherent(self):
        """Règles de Walker t/p/f : t multiple de p, et 0 ≤ f < p."""
        if self.nombre_satellites % self.nombre_plans != 0:
            raise ValueError("le nombre de satellites doit être un multiple du nombre de plans")
        if not 0 <= self.phasage < self.nombre_plans:
            raise ValueError("le phasage doit vérifier 0 ≤ f < nombre de plans")
        return self


class ParametresAnimation(ParametresArchitecture):
    """Architecture + options du scénario : ce qu'il faut pour animer une semaine."""

    navires_mobiles: bool = False   # les navires se déplacent (voir navires.py)
    imprevus: bool = False          # pannes de satellites et passages ratés (voir imprevus.py)


class ParametresSimulation(ParametresAnimation):
    """Architecture + options + paramètres de l'étude Monte Carlo."""

    delai_acces_h: float = Field(3.0, ge=BORNES["delai_acces_h"][0], le=BORNES["delai_acces_h"][1])
    n_tirages: int = Field(TIRAGES_PAR_DEFAUT, ge=BORNES["n_tirages"][0], le=BORNES["n_tirages"][1])

    @model_validator(mode="after")
    def budget_respecte(self):
        """Refuse les demandes trop longues à calculer pour le serveur."""
        if self.nombre_satellites * self.n_tirages > BUDGET_SATELLITES_TIRAGES:
            maximum = BUDGET_SATELLITES_TIRAGES // self.nombre_satellites
            raise ValueError(
                f"calcul trop long : avec {self.nombre_satellites} satellites, {maximum} tirages au plus"
            )
        return self


# ---------------------------------------------------------------------------
# Contexte : fichiers de configuration chargés une seule fois
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def contexte() -> dict:
    """Charge le scénario, les exigences, le registre et les architectures d'exemple.

    Retourne
    --------
    Dictionnaire : scenario, exigences, registre, fichiers (pour l'empreinte),
    architectures ({nom: ParametresArchitecture}), bareme (coûts fictifs) et zone_geojson
    (contour de la zone).
    """
    chemin_scenario = DOSSIER_CONFIG / FICHIER_SCENARIO
    scenario = charger_scenario(chemin_scenario)

    # Architectures d'exemple : les fichiers systeme_*.yaml, traduits en paramètres d'interface
    architectures: dict[str, ParametresArchitecture] = {}
    for chemin in sorted(DOSSIER_CONFIG.glob("systeme_*.yaml")):
        donnees = yaml.safe_load(chemin.read_text(encoding="utf-8"))
        architectures[str(donnees["nom"])] = parametres_depuis_fichier(donnees)

    # Contour de la zone surveillée, transmis tel quel à la carte
    fichier_zone = chemin_scenario.parent / yaml.safe_load(chemin_scenario.read_text(encoding="utf-8"))["zone"]["fichier"]
    dossier_zones = chemin_scenario.parent / "zones"

    return {
        "scenario": scenario,
        "exigences": charger_exigences(DOSSIER_CONFIG / FICHIER_EXIGENCES),
        "registre": charger_registre(DOSSIER_CONFIG / FICHIER_HYPOTHESES),
        # Fichiers qui définissent l'étude, hors système (même liste que la ligne de commande)
        "fichiers": [
            chemin_scenario, DOSSIER_CONFIG / FICHIER_EXIGENCES, DOSSIER_CONFIG / FICHIER_HYPOTHESES,
            *sorted(dossier_zones.glob("*.geojson")),
        ],
        "architectures": architectures,
        "bareme": charger_bareme(DOSSIER_CONFIG / FICHIER_COUTS),
        "zone_geojson": json.loads(fichier_zone.read_text(encoding="utf-8")),
    }


def parametres_depuis_fichier(donnees: dict) -> ParametresArchitecture:
    """Traduit le contenu d'un fichier systeme_*.yaml en paramètres d'interface."""
    c, capteur = donnees["constellation"], donnees["capteur"]
    return ParametresArchitecture(
        nombre_satellites=c["nombre_satellites"],
        nombre_plans=c["nombre_plans"],
        phasage=c["phasage"],
        etalement_raan_deg=int(c.get("etalement_raan_deg", 360)),
        altitude_km=c["altitude_km"],
        inclinaison=c["inclinaison_deg"],
        masque_elevation_deg=capteur["masque_elevation_deg"],
        demi_angle_champ_deg=capteur.get("demi_angle_champ_deg"),
    )


def systeme_depuis_parametres(parametres: ParametresArchitecture) -> Systeme:
    """Construit le Systeme correspondant aux paramètres, par la même fonction que le YAML.

    Le nom reprend celui de l'architecture d'exemple si les paramètres sont identiques,
    sinon un nom construit sur le même modèle (ex. « walker_12_3_1_520km »).
    """
    architecture = ParametresArchitecture(**parametres.model_dump(include=set(ParametresArchitecture.model_fields)))
    nom = next(
        (n for n, p in contexte()["architectures"].items() if p == architecture),
        f"{MOTIFS[float(parametres.etalement_raan_deg)]}_{parametres.nombre_satellites}_"
        f"{parametres.nombre_plans}_{parametres.phasage}_{parametres.altitude_km:g}km",
    )
    return construire_systeme({
        "nom": nom,
        "constellation": {
            "type": "walker",
            "altitude_km": parametres.altitude_km,
            "inclinaison_deg": parametres.inclinaison,
            "nombre_satellites": parametres.nombre_satellites,
            "nombre_plans": parametres.nombre_plans,
            "phasage": parametres.phasage,
            "etalement_raan_deg": parametres.etalement_raan_deg,
            "raan_origine_deg": 0,
        },
        "capteur": {
            "masque_elevation_deg": parametres.masque_elevation_deg,
            "demi_angle_champ_deg": parametres.demi_angle_champ_deg,
        },
        "hypotheses": HYPOTHESES_SYSTEME,
    })


# ---------------------------------------------------------------------------
# Conversion en JSON
# ---------------------------------------------------------------------------
def nombre_ou_rien(valeur: float) -> float | None:
    """NaN (non calculable) devient None, car le JSON standard n'accepte pas NaN."""
    return None if valeur is None or not np.isfinite(valeur) else float(valeur)


def liste_json(tableau: np.ndarray, decimales: int | None = None) -> list:
    """Tableau numpy → liste JSON (NaN → None), éventuellement arrondie pour alléger la réponse."""
    valeurs = np.round(tableau, decimales) if decimales is not None else tableau
    return [nombre_ou_rien(v) for v in valeurs.tolist()]


def intervalles_json(intervalles: list[tuple[float, float]]) -> list[list[float]]:
    """Liste d'intervalles [début, fin] ; les nombres entiers perdent leur « .0 » inutile."""
    return [[int(v) if float(v).is_integer() else v for v in intervalle] for intervalle in intervalles]


def cout_json(parametres: ParametresArchitecture) -> dict:
    """Coût fictif de l'architecture (M€), total et détail."""
    cout = cout_constellation(
        contexte()["bareme"], parametres.nombre_satellites, parametres.nombre_plans, parametres.altitude_km
    )
    return {
        "total_meur": round(cout.total_meur, 1),
        "satellites_meur": round(cout.satellites_meur, 1),
        "lancements_meur": round(cout.lancements_meur, 1),
    }


def exigence_json(e: Exigence) -> dict:
    """Description d'une exigence pour l'interface."""
    return {
        "id": e.id, "libelle": e.libelle, "metrique": e.metrique, "sens": e.sens, "seuil": e.seuil,
        "unite": e.unite, "confiance": e.confiance, "methode": e.methode,
    }


# ---------------------------------------------------------------------------
# Calculs : appel du paquet et traduction des résultats en JSON (sans protection)
# ---------------------------------------------------------------------------
def calculer_simulation(parametres: ParametresSimulation) -> dict:
    """Simule une architecture et met en forme verdicts, valeurs par tirage et convergence."""
    ctx = contexte()
    scenario: Scenario = adapter_scenario(
        ctx["scenario"], n_tirages=parametres.n_tirages, delai_acces_h=parametres.delai_acces_h,
        navires_mobiles=parametres.navires_mobiles, imprevus=parametres.imprevus,
    )
    systeme = systeme_depuis_parametres(parametres)

    debut = time.perf_counter()
    resultats, verdicts = verifier_architecture(scenario, systeme, ctx["exigences"])
    # Générateur de la courbe de convergence : distinct de celui des verdicts
    rng_convergence = np.random.default_rng(np.random.SeedSequence(scenario.graine).spawn(1)[0])
    convergences = [convergence_exigence(v.exigence, resultats, v, rng_convergence) for v in verdicts]
    duree_s = time.perf_counter() - debut

    return {
        "architecture": {
            "nom": systeme.nom, "resume": systeme.resume, "parametres": parametres.model_dump(),
            "cout": cout_json(parametres),
        },
        "scenario": {
            "nom": scenario.nom, "n_tirages": scenario.n_tirages, "graine": scenario.graine,
            "delai_acces_h": scenario.delai_acces_h, "duree_h": scenario.duree_h, "pas_s": scenario.pas_s,
        },
        "empreinte": empreinte_configuration(ctx["fichiers"], parametres.model_dump()),
        "duree_calcul_s": round(duree_s, 2),
        "verdicts": [
            {
                **exigence_json(v.exigence),
                "estimation": v.estimation, "borne_inf": v.borne_inf, "borne_sup": v.borne_sup,
                "marge": v.marge, "statut": v.statut,
            }
            for v in verdicts
        ],
        # Une liste par colonne, un élément par tirage (comme tirages.csv)
        "tirages": {
            "graine": [t.graine for t in resultats.tirages],
            "date_debut": [t.date_debut.isoformat() for t in resultats.tirages],
            "nombre_navires": [t.nombre_navires for t in resultats.tirages],
            **{
                metrique: liste_json(resultats.valeurs(metrique), 4)
                for metrique in ("revisite_moyenne_h", "trou_max_p95_h", "temps_reponse_moyen_h", "taux_acces_delai")
            },
        },
        # Par exigence : estimation et bornes après 1, 2, … n tirages
        "convergence": {
            c.exigence.id: {
                "metrique": c.exigence.metrique,
                "estimation": liste_json(c.estimations, 4),
                "borne_inf": liste_json(c.bornes_inf, 4),
                "borne_sup": liste_json(c.bornes_sup, 4),
            }
            for c in convergences
        },
    }


def calculer_donnees_animation(parametres: ParametresAnimation) -> dict:
    """Calcule et met en forme les données d'animation d'une semaine (tirage n° 0 de l'étude)."""
    ctx = contexte()
    systeme = systeme_depuis_parametres(parametres)
    scenario = adapter_scenario(
        ctx["scenario"], navires_mobiles=parametres.navires_mobiles, imprevus=parametres.imprevus
    )
    donnees = calculer_animation(scenario, systeme)

    return {
        "architecture": {"nom": systeme.nom, "resume": systeme.resume, "cout": cout_json(parametres)},
        "date_debut": donnees.date_debut.isoformat(),
        "duree_h": donnees.duree_h,
        "pas_affichage_s": donnees.pas_affichage_s,
        "pas_calcul_s": donnees.pas_calcul_s,
        "altitude_km": donnees.altitude_m / 1e3,
        "rayon_empreinte_deg": donnees.rayon_empreinte_deg,
        "rayon_masque_deg": donnees.rayon_masque_deg,
        "rayon_champ_deg": donnees.rayon_champ_deg,
        # Trace du satellite de référence ; 2 décimales de degré (≈ 1 km) suffisent pour la carte
        "trace": {"lat": liste_json(donnees.trace_lat_deg, 2), "lon": liste_json(donnees.trace_lon_deg, 2)},
        # Chaque satellite suit cette trace avec une avance et un écart de longitude (voir animation.py)
        "satellites": [
            {
                "plan": s.plan, "decalage_min": round(s.decalage_s / 60.0, 4),
                "ecart_lon_deg": round(s.ecart_lon_deg, 3), "en_panne": s.en_panne,
            }
            for s in donnees.satellites
        ],
        # Étapes de la route d'un navire : [début (min), latitude, longitude, vitesse (nœuds), cap (°)]
        "navires": [
            {
                "numero": numero,
                "etapes": [
                    [round(e.debut_min, 1), round(e.lat_deg, 3), round(e.lon_deg, 3),
                     round(e.vitesse_noeuds, 1), round(e.cap_deg)]
                    for e in n.etapes
                ],
                "acces_min": intervalles_json(n.acces_min),
                "nombre_acces": n.nombre_acces,
                "revisite_moyenne_h": round(n.revisite_moyenne_h, 3),
                "trou_max_min": list(n.trou_max_min),
                "distance_km": round(n.distance_km),
            }
            for numero, n in enumerate(donnees.navires, start=1)
        ],
        "zone_vue": {
            "acces_min": intervalles_json(donnees.zone_vue_min),
            "trou_max_min": list(donnees.trou_max_min),
        },
        "cases": {
            "taille_deg": TAILLE_CASE_DEG,
            "liste": [
                {
                    "lat": c.lat_min_deg, "lon": c.lon_min_deg,
                    "acces_min": intervalles_json(c.acces_min), "trou_max_min": c.trou_max_min,
                }
                for c in donnees.cases
            ],
        },
    }


# ---------------------------------------------------------------------------
# Service protégé : cache, enveloppe par visiteur, file de calcul
# ---------------------------------------------------------------------------
cache_simulations = CacheBorne(TAILLE_CACHE)
cache_animations = CacheBorne(TAILLE_CACHE)
file_de_calcul = FileDeCalcul(ATTENTE_MAX, DELAI_ATTENTE_CALCUL_S)
limiteur_simulations = LimiteurParVisiteur(ENVELOPPE_SIMULATION, FENETRE_LIMITE_S)
limiteur_animations = LimiteurParVisiteur(ANIMATIONS_PAR_FENETRE, FENETRE_LIMITE_S)


def adresse_visiteur(requete: Request) -> str:
    """Adresse IP du visiteur (transmise par le proxy grâce à --proxy-headers)."""
    return requete.client.host if requete.client else "inconnu"


def servir(cle: str, cache: CacheBorne, limiteur: LimiteurParVisiteur | None, cout: float,
           visiteur: str, calcul) -> dict:
    """Sert une demande de calcul en appliquant les protections, dans cet ordre :

    1. déjà en cache : réponse immédiate, gratuite pour le visiteur ;
    2. enveloppe du visiteur : refus (429) si elle est épuisée ;
    3. file de calcul : refus (503) si trop de demandes attendent déjà ;
    4. calcul, puis mise en cache.

    Paramètres
    ----------
    cle : texte JSON canonique des paramètres
    cache : cache du point d'entrée
    limiteur : enveloppe par visiteur (None = pas de limite, pour le préchauffage)
    cout : coût de la demande dans l'unité du limiteur
    visiteur : adresse du visiteur
    calcul : fonction sans argument qui fait le calcul
    """
    deja_calcule = cache.lire(cle)
    if deja_calcule is not None:
        return deja_calcule

    if limiteur is not None:
        try:
            limiteur.consommer(visiteur, cout)
        except LimiteDepassee as e:
            minutes = max(1, math.ceil(e.attente_s / 60))
            raise HTTPException(
                status_code=429,
                detail=[f"Trop de calculs demandés depuis votre connexion : réessayez dans {minutes} min. "
                        "Les architectures d'exemple restent disponibles."],
                headers={"Retry-After": str(math.ceil(e.attente_s))},
            ) from e

    try:
        resultat = file_de_calcul.executer(calcul)
    except ServeurOccupe as e:
        raise HTTPException(
            status_code=503, detail=["Le serveur est occupé par d'autres calculs : réessayez dans un instant."],
            headers={"Retry-After": "10"},
        ) from e
    except ValueError as e:   # incohérence détectée par le paquet (ex. orbite impossible)
        raise HTTPException(status_code=422, detail=[str(e)]) from e

    cache.ecrire(cle, resultat)
    return resultat


def prechauffer() -> None:
    """Calcule à l'avance les architectures d'exemple avec les réglages par défaut.

    Elles s'affichent ainsi immédiatement pour tous les visiteurs, sans consommer leur
    enveloppe : la démonstration reste utilisable même quand le serveur est sollicité.
    """
    for architecture in contexte()["architectures"].values():
        parametres = ParametresSimulation(**architecture.model_dump())
        animation = ParametresAnimation(**architecture.model_dump())
        try:
            servir(animation.model_dump_json(), cache_animations, None, 0, "prechauffage",
                   lambda: calculer_donnees_animation(animation))
            servir(parametres.model_dump_json(), cache_simulations, None, 0, "prechauffage",
                   lambda: calculer_simulation(parametres))
        except HTTPException:
            return   # serveur déjà occupé : les visiteurs déclencheront les calculs eux-mêmes


@asynccontextmanager
async def cycle_de_vie(_application: FastAPI):
    """Au démarrage du service : préchauffage du cache en arrière-plan (désactivable)."""
    if os.environ.get("SIMU_MISSION_PRECHAUFFAGE", "1") == "1":
        threading.Thread(target=prechauffer, name="prechauffage", daemon=True).start()
    yield


# ---------------------------------------------------------------------------
# Application FastAPI
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Simulateur de performance mission",
    version=__version__,
    description="Couverture, revisite, Monte Carlo et vérification des exigences. Données fictives.",
    lifespan=cycle_de_vie,
    # Pas de documentation interactive publique : moins de surface exposée
    docs_url=None, redoc_url=None, openapi_url=None,
)

# En-têtes de sécurité ajoutés à toutes les réponses :
# - la page ne charge et ne contacte que son propre site (même règle dans web/index.html) ;
# - elle ne peut pas être affichée dans le cadre d'un autre site (piège au clic) ;
# - le navigateur ne devine pas le type des fichiers et ne transmet pas l'adresse d'origine.
EN_TETES_SECURITE = {
    "Content-Security-Policy": (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "object-src 'none'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
}


@app.middleware("http")
async def filtrer_et_securiser(requete: Request, suite):
    """Refuse les requêtes trop volumineuses, puis ajoute les en-têtes de sécurité."""
    longueur = requete.headers.get("content-length")
    if longueur is not None and (not longueur.isdigit() or int(longueur) > TAILLE_MAX_REQUETE_OCTETS):
        reponse = JSONResponse(status_code=413, content={"detail": ["Requête trop volumineuse."]})
    else:
        reponse = await suite(requete)
    for nom, valeur in EN_TETES_SECURITE.items():
        reponse.headers.setdefault(nom, valeur)
    return reponse

# Compression des réponses : l'animation (~250 Ko de JSON) est divisée par trois, utile sur téléphone
app.add_middleware(GZipMiddleware, minimum_size=TAILLE_MIN_COMPRESSION_OCTETS)

# Traduction des messages d'erreur de validation les plus courants (pydantic les écrit en anglais)
MESSAGES_VALIDATION = {
    "greater_than_equal": "doit être supérieur ou égal à {ge}",
    "less_than_equal": "doit être inférieur ou égal à {le}",
    "int_parsing": "doit être un nombre entier",
    "int_from_float": "doit être un nombre entier",
    "float_parsing": "doit être un nombre",
    "literal_error": "valeur non autorisée (attendu : {expected})",
    "missing": "champ obligatoire",
    "json_invalid": "corps de requête JSON invalide",
}


@app.exception_handler(RequestValidationError)
async def erreur_de_validation(_requete: Request, erreur: RequestValidationError) -> JSONResponse:
    """Renvoie les erreurs de saisie en français, une par paramètre fautif (code HTTP 422)."""
    messages = []
    for e in erreur.errors():
        champ = ".".join(str(x) for x in e["loc"] if x != "body") or "paramètres"
        modele = MESSAGES_VALIDATION.get(e["type"])
        if modele:
            contexte_erreur = {cle: str(valeur) for cle, valeur in e.get("ctx", {}).items()}
            # Les valeurs attendues arrivent sous la forme « 180 or 360 »
            contexte_erreur = {cle: valeur.replace(" or ", " ou ") for cle, valeur in contexte_erreur.items()}
            texte = modele.format(**contexte_erreur)
        else:
            # Nos propres contrôles (ValueError) arrivent préfixés « Value error, »
            texte = str(e["msg"]).removeprefix("Value error, ")
        messages.append(f"{champ} : {texte}")
    return JSONResponse(status_code=422, content={"detail": messages})


@app.get("/api/sante")
def sante() -> dict:
    """Vérification que le service répond (utilisée par la sonde du serveur)."""
    return {"statut": "ok", "version": __version__}


@app.get("/api/configurations")
def configurations() -> dict:
    """Tout ce dont l'interface a besoin au démarrage."""
    ctx = contexte()
    scenario: Scenario = ctx["scenario"]
    return {
        "scenario": {
            "nom": scenario.nom, "description": scenario.description, "version": scenario.version,
            "duree_h": scenario.duree_h, "pas_s": scenario.pas_s, "graine": scenario.graine,
            "delai_acces_h": scenario.delai_acces_h,
            "nombre_navires": [scenario.nombre_navires_min, scenario.nombre_navires_max],
            "vitesse_noeuds": [scenario.vitesse_min_noeuds, scenario.vitesse_max_noeuds],
            "probabilite_panne_satellite": scenario.probabilite_panne_satellite,
            "probabilite_detection_passage": scenario.probabilite_detection_passage,
            "zone": ctx["zone_geojson"],
        },
        "architectures": [
            {"nom": nom, "resume": systeme_depuis_parametres(p).resume, "parametres": p.model_dump()}
            for nom, p in ctx["architectures"].items()
        ],
        "exigences": [exigence_json(e) for e in ctx["exigences"]],
        "hypotheses": [{"id": i, **h} for i, h in ctx["registre"].items()],
        "bornes": {**BORNES, "tirages_par_defaut": TIRAGES_PAR_DEFAUT, "budget_satellites_tirages": BUDGET_SATELLITES_TIRAGES},
    }


@app.post("/api/simuler")
def simuler(parametres: ParametresSimulation, requete: Request) -> dict:
    """Simule une architecture et rend les verdicts, les valeurs par tirage et la convergence."""
    return servir(
        parametres.model_dump_json(), cache_simulations, limiteur_simulations,
        cout=parametres.nombre_satellites * parametres.n_tirages,
        visiteur=adresse_visiteur(requete),
        calcul=lambda: calculer_simulation(parametres),
    )


@app.post("/api/animation")
def animation(parametres: ParametresAnimation, requete: Request) -> dict:
    """Données d'animation d'une semaine (tirage n° 0 de l'étude) pour une architecture."""
    return servir(
        parametres.model_dump_json(), cache_animations, limiteur_animations,
        cout=1, visiteur=adresse_visiteur(requete),
        calcul=lambda: calculer_donnees_animation(parametres),
    )


# Type des polices woff2, absent de la table de Python sur certaines machines
mimetypes.add_type("font/woff2", ".woff2")

# Page web : montée en dernier pour ne pas masquer les routes /api
if DOSSIER_WEB.is_dir():
    app.mount("/", StaticFiles(directory=DOSSIER_WEB, html=True), name="web")

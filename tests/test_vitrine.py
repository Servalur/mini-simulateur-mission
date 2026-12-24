"""Tests de l'export de la vitrine (scripts/exporter_vitrine.py).

La vitrine est lue par le navigateur sans aucun serveur de calcul : on vérifie que les
fichiers existent là où la page les cherche, et qu'ils disent la même chose que les
résultats publiés dans exemples/. Export réduit à 3 tirages pour rester rapide.
"""

import csv
import json
from pathlib import Path

import pytest
from exporter_vitrine import exporter

from simu_mission.api import DOSSIER_WEB, contexte

EXEMPLES = Path(__file__).resolve().parents[1] / "exemples" / "comparaison"
TIRAGES_TEST = 3
ARCHITECTURES = ["etoile_12_4_520km", "walker_12_3_1_520km", "walker_12_4_1_520km", "walker_6_3_1_520km"]


@pytest.fixture(scope="module")
def vitrine(tmp_path_factory) -> Path:
    """Vitrine exportée une seule fois, dans un dossier temporaire, pour tous les tests du module."""
    dossier = tmp_path_factory.mktemp("vitrine") / "site"
    assert sorted(exporter(dossier, TIRAGES_TEST)) == ARCHITECTURES
    return dossier


def lire(chemin: Path) -> dict:
    """Relit un JSON en refusant NaN et Infinity, que les navigateurs n'acceptent pas."""
    def refuser(constante):
        raise AssertionError(f"{constante} dans {chemin.name}")
    return json.loads(chemin.read_text(encoding="utf-8"), parse_constant=refuser)


def test_page_copiee_a_l_identique(vitrine):
    """La vitrine utilise la même page que le site en direct, sans version à part."""
    for fichier in ("index.html", "app.js", "style.css"):
        assert (vitrine / fichier).read_bytes() == (DOSSIER_WEB / fichier).read_bytes()


def test_configurations_annonce_les_architectures_exportees(vitrine):
    """Chaque architecture proposée dans la liste possède bien ses deux fichiers."""
    configurations = lire(vitrine / "donnees" / "configurations.json")
    assert sorted(a["nom"] for a in configurations["architectures"]) == ARCHITECTURES
    for nom in ARCHITECTURES:
        dossier = vitrine / "donnees" / "architectures" / nom
        assert (dossier / "simuler.json").is_file() and (dossier / "animation.json").is_file()


@pytest.mark.parametrize("nom", ARCHITECTURES)
def test_simulation_identique_aux_exemples_publies(vitrine, nom):
    """Les tirages exportés sont les premiers tirages de l'étude publiée (même graine)."""
    simulation = lire(vitrine / "donnees" / "architectures" / nom / "simuler.json")
    assert simulation["architecture"]["nom"] == nom
    assert simulation["scenario"]["n_tirages"] == TIRAGES_TEST
    assert len(simulation["verdicts"]) == len(contexte()["exigences"])
    # Dépend de la machine : absente, pour que deux exports soient identiques
    assert "duree_calcul_s" not in simulation

    with (EXEMPLES / nom / "tirages.csv").open(encoding="utf-8") as fichier:
        attendus = list(csv.DictReader(fichier))[:TIRAGES_TEST]
    for metrique in ("revisite_moyenne_h", "trou_max_p95_h", "taux_acces_delai"):
        assert simulation["tirages"][metrique] == pytest.approx(
            [float(ligne[metrique]) for ligne in attendus], abs=1e-3)


@pytest.mark.parametrize("nom", ARCHITECTURES)
def test_animation_complete(vitrine, nom):
    """Une trace par satellite, des navires, et la bonne architecture dans le bon dossier."""
    animation = lire(vitrine / "donnees" / "architectures" / nom / "animation.json")
    assert animation["architecture"]["nom"] == nom
    assert len(animation["satellites"]) == contexte()["architectures"][nom].nombre_satellites
    assert animation["navires"]

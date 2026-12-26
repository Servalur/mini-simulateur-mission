"""Tests de l'export de la vitrine (scripts/exporter_vitrine.py).

La vitrine est lue par le navigateur sans aucun serveur de calcul : on vérifie que les
fichiers existent là où la page les cherche, et qu'ils disent la même chose que les
résultats publiés dans exemples/. Export réduit (petite grille, 3 tirages) pour rester rapide.
"""

import csv
import json
import re
from pathlib import Path

import pytest
from exporter_vitrine import GRILLE, VARIANTES, architectures_de_la_grille, exporter

from simu_mission.api import DOSSIER_WEB, configurations, contexte

EXEMPLES = Path(__file__).resolve().parents[1] / "exemples" / "comparaison"
TIRAGES_TEST = 3

# Petite grille qui contient les quatre exemples (3 ou 4 plans, 2 à 4 satellites par plan, 520 km)
PETITE_GRILLE = {
    "etalement_raan_deg": [180, 360], "nombre_plans": [3, 4], "satellites_par_plan": [2, 3, 4], "altitude_km": [520],
}
ARCHITECTURES = ["etoile_12_4_520km", "walker_12_3_1_520km", "walker_12_4_1_520km", "walker_6_3_1_520km"]


@pytest.fixture(scope="module")
def vitrine(tmp_path_factory) -> Path:
    """Vitrine exportée une seule fois, dans un dossier temporaire, pour tous les tests du module."""
    dossier = tmp_path_factory.mktemp("vitrine") / "site"
    noms = exporter(dossier, TIRAGES_TEST, PETITE_GRILLE)
    assert len(noms) == len(set(noms)) == 12        # 2 motifs × 2 × 3 × 1
    assert set(ARCHITECTURES) <= set(noms)
    return dossier


def lire(chemin: Path) -> dict:
    """Relit un JSON en refusant NaN et Infinity, que les navigateurs n'acceptent pas."""
    def refuser(constante):
        raise AssertionError(f"{constante} dans {chemin.name}")
    return json.loads(chemin.read_text(encoding="utf-8"), parse_constant=refuser)


def test_grille_publiee_contient_les_exemples():
    """Les quatre exemples de la liste doivent être atteignables avec les curseurs de la vitrine."""
    grille = architectures_de_la_grille(GRILLE)
    assert len(grille) == 176                       # (6 + 5) motifs-plans × 4 par plan × 4 altitudes
    for exemple in configurations()["architectures"]:
        attendu = {cle: exemple["parametres"][cle] for cle in grille[0]}
        assert attendu in grille, exemple["nom"]


def test_reglages_fixes_de_la_grille_communs_aux_exemples():
    """La page complète les réglages absents de la grille avec ceux du premier exemple."""
    fixes = [{cle: a["parametres"][cle] for cle in ("inclinaison", "masque_elevation_deg", "demi_angle_champ_deg")}
             for a in configurations()["architectures"]]
    assert all(f == fixes[0] for f in fixes)
    assert fixes[0] == {"inclinaison": "heliosynchrone", "masque_elevation_deg": 10, "demi_angle_champ_deg": 50}


def test_page_copiee_a_l_identique(vitrine):
    """La vitrine utilise la même page que le site en direct, sans version à part."""
    for fichier in DOSSIER_WEB.iterdir():
        if fichier.is_file():
            assert (vitrine / fichier.name).read_bytes() == fichier.read_bytes()


def test_chaque_position_des_curseurs_a_ses_fichiers(vitrine):
    """Toute combinaison annoncée par la grille existe, avec ses quatre variantes et sa trajectoire."""
    donnees = vitrine / "donnees"
    assert lire(donnees / "configurations.json")["grille"] == PETITE_GRILLE
    synthese = lire(donnees / "synthese.json")
    assert synthese["n_tirages"] == TIRAGES_TEST
    for ligne in synthese["constellations"]:
        for variante in VARIANTES:
            assert (donnees / "constellations" / ligne["nom"] / f"{variante}.json").is_file()
        assert (donnees / "traces" / f"{ligne['altitude_km']}.json").is_file()


def test_noms_de_dossier_reconstruits_par_la_page(vitrine):
    """Même règle de nom que nomConstellation (commun.js) : exemples du YAML, sinon motif_t_p_f_altitude."""
    for ligne in lire(vitrine / "donnees" / "synthese.json")["constellations"]:
        plans, total = ligne["nombre_plans"], ligne["nombre_plans"] * ligne["satellites_par_plan"]
        motif = "etoile" if ligne["etalement_raan_deg"] == 180 else "walker"
        attendu = f"{motif}_{total}_{plans}_{min(1, plans - 1)}_{ligne['altitude_km']}km"
        assert ligne["nom"] in (attendu, *ARCHITECTURES)
    script = (DOSSIER_WEB / "commun.js").read_text(encoding="utf-8")
    assert re.search(r"`\$\{motif\}_\$\{p\.nombre_satellites\}_\$\{p\.nombre_plans\}_\$\{p\.phasage\}_\$\{p\.altitude_km\}km`", script)


@pytest.mark.parametrize("nom", ARCHITECTURES)
def test_simulation_identique_aux_exemples_publies(vitrine, nom):
    """Les tirages exportés sont les premiers tirages de l'étude publiée (même graine)."""
    simulation = lire(vitrine / "donnees" / "constellations" / nom / "fixes.json")["simulation"]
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


def test_synthese_dit_la_meme_chose_que_le_detail(vitrine):
    """Le graphique de comparaison (synthèse) et la fiche d'une constellation donnent les mêmes verdicts."""
    donnees = vitrine / "donnees"
    for ligne in lire(donnees / "synthese.json")["constellations"]:
        for variante, resultats in ligne["resultats"].items():
            detail = lire(donnees / "constellations" / ligne["nom"] / f"{variante}.json")["simulation"]
            assert detail["architecture"]["cout"]["total_meur"] == ligne["cout_meur"]
            assert [v["statut"] for v in detail["verdicts"]] == resultats["statuts"]
            assert [v["estimation"] for v in detail["verdicts"]] == pytest.approx(resultats["estimations"], abs=1e-4)


def test_animation_complete(vitrine):
    """Un repère par satellite, des navires, et une route pour chacun quand ils bougent."""
    dossier = vitrine / "donnees" / "constellations" / "etoile_12_4_520km"
    fixes, mobiles = (lire(dossier / f"{v}.json")["animation"] for v in ("fixes", "mobiles"))
    assert len(fixes["satellites"]) == len(mobiles["satellites"]) == 12
    assert fixes["navires"] and fixes["cases"]["liste"]
    assert all(len(n["etapes"]) == 1 for n in fixes["navires"])
    assert all(len(n["etapes"]) >= 2 for n in mobiles["navires"])
    # La trajectoire, commune à une altitude, est rangée à part pour ne pas être téléchargée à chaque essai
    assert "trace" not in fixes
    assert set(lire(vitrine / "donnees" / "traces" / "520.json")) == {"lat", "lon"}

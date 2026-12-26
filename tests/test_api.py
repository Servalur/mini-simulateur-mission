"""Tests de l'API web : chaque point d'entrée, y compris les entrées invalides.

On utilise le client de test de FastAPI : il appelle l'application directement,
sans lancer de serveur. Les simulations sont réduites à 3 tirages pour rester rapides.
"""

import csv
import re
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from simu_mission.api import app
from simu_mission.scenario import adapter_scenario, charger_scenario
from simu_mission.systeme import charger_systeme
from simu_mission.verification import charger_exigences, verifier_architecture

RACINE = Path(__file__).resolve().parents[1]
CONFIG = RACINE / "config"
EXEMPLES = RACINE / "exemples" / "comparaison"

client = TestClient(app)

# Paramètres de l'architecture d'exemple « Walker étoile 12/4/1 » (systeme_etoile_12_4.yaml)
ETOILE = {
    "nombre_satellites": 12, "nombre_plans": 4, "phasage": 1, "etalement_raan_deg": 180,
    "altitude_km": 520, "inclinaison": "heliosynchrone", "masque_elevation_deg": 10,
    "demi_angle_champ_deg": 50,
}
TIRAGES_TEST = 3


def premiere_ligne_csv(nom_architecture: str) -> dict[str, str]:
    """Première ligne (tirage n° 0) du fichier tirages.csv d'une architecture d'exemple."""
    with (EXEMPLES / nom_architecture / "tirages.csv").open(encoding="utf-8") as fichier:
        return next(csv.DictReader(fichier))


# ---------------------------------------------------------------------------
# GET /api/sante et /api/configurations
# ---------------------------------------------------------------------------
def test_sante():
    reponse = client.get("/api/sante")
    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "ok"


def test_configurations():
    donnees = client.get("/api/configurations").json()
    assert donnees["scenario"]["nom"] == "peche_illegale_zone_fictive"
    assert donnees["scenario"]["zone"]["type"] == "FeatureCollection"
    # Les quatre architectures d'exemple, avec le résumé affiché dans les rapports
    noms = {a["nom"] for a in donnees["architectures"]}
    assert noms == {"etoile_12_4_520km", "walker_12_3_1_520km", "walker_12_4_1_520km", "walker_6_3_1_520km"}
    etoile = next(a for a in donnees["architectures"] if a["nom"] == "etoile_12_4_520km")
    assert etoile["resume"] == charger_systeme(CONFIG / "systeme_etoile_12_4.yaml").resume
    assert [e["id"] for e in donnees["exigences"]] == ["MIS-001", "MIS-002", "MIS-003", "MIS-004"]
    assert any(h["statut"] == "à confirmer" for h in donnees["hypotheses"])


# ---------------------------------------------------------------------------
# POST /api/simuler
# ---------------------------------------------------------------------------
def test_simuler_identique_a_la_ligne_de_commande():
    """Critère IHM-04 : l'API rend les mêmes verdicts que la chaîne de la ligne de commande."""
    reponse = client.post("/api/simuler", json={**ETOILE, "n_tirages": TIRAGES_TEST})
    assert reponse.status_code == 200
    donnees = reponse.json()

    # Référence : fichier YAML + même fonction de calcul que cli.py
    scenario = adapter_scenario(charger_scenario(CONFIG / "scenario_peche_illegale.yaml"), n_tirages=TIRAGES_TEST)
    _, verdicts = verifier_architecture(
        scenario, charger_systeme(CONFIG / "systeme_etoile_12_4.yaml"), charger_exigences(CONFIG / "exigences.yaml")
    )
    for attendu, obtenu in zip(verdicts, donnees["verdicts"]):
        assert obtenu["id"] == attendu.exigence.id
        assert obtenu["statut"] == attendu.statut
        assert obtenu["estimation"] == attendu.estimation
        assert (obtenu["borne_inf"], obtenu["borne_sup"]) == (attendu.borne_inf, attendu.borne_sup)

    # Le tirage n° 0 est celui de l'étude publiée
    ligne = premiere_ligne_csv("etoile_12_4_520km")
    assert donnees["tirages"]["graine"][0] == int(ligne["graine"])
    assert donnees["tirages"]["revisite_moyenne_h"][0] == pytest.approx(float(ligne["revisite_moyenne_h"]), abs=1e-4)
    assert donnees["architecture"]["nom"] == "etoile_12_4_520km"


def test_simuler_convergence():
    donnees = client.post("/api/simuler", json={**ETOILE, "n_tirages": TIRAGES_TEST}).json()
    for verdict in donnees["verdicts"]:
        courbe = donnees["convergence"][verdict["id"]]
        assert len(courbe["estimation"]) == TIRAGES_TEST
        # Le dernier point de la courbe est le verdict (arrondi à 4 décimales dans la réponse)
        assert courbe["estimation"][-1] == pytest.approx(verdict["estimation"], abs=1e-4)
        assert courbe["borne_sup"][-1] == pytest.approx(verdict["borne_sup"], abs=1e-4)
    # Bootstrap sur un seul tirage : borne non calculable, transmise comme null
    assert donnees["convergence"]["MIS-001"]["borne_inf"][0] is None


def test_simuler_utilise_le_cache():
    """Deux demandes identiques : la seconde vient du cache (même durée de calcul affichée)."""
    corps = {**ETOILE, "n_tirages": TIRAGES_TEST, "delai_acces_h": 2.5}
    premiere = client.post("/api/simuler", json=corps).json()
    seconde = client.post("/api/simuler", json=corps).json()
    assert premiere == seconde
    assert premiere["scenario"]["delai_acces_h"] == 2.5


def test_empreinte_change_avec_les_parametres():
    a = client.post("/api/simuler", json={**ETOILE, "n_tirages": TIRAGES_TEST}).json()
    b = client.post("/api/simuler", json={**ETOILE, "n_tirages": TIRAGES_TEST, "masque_elevation_deg": 15}).json()
    assert a["empreinte"] != b["empreinte"]


@pytest.mark.parametrize(
    "modification, extrait_message",
    [
        ({"nombre_satellites": 10}, "multiple du nombre de plans"),     # 10 satellites sur 4 plans
        ({"phasage": 4}, "phasage"),                                    # f doit être < p
        ({"n_tirages": 300}, "inférieur ou égal à 200"),
        ({"n_tirages": 1}, "supérieur ou égal à 2"),
        ({"nombre_satellites": 48, "n_tirages": 200}, "calcul trop long"),
        ({"altitude_km": 100}, "altitude_km"),
        ({"etalement_raan_deg": 270}, "etalement_raan_deg"),
        ({"inclinaison": 200}, "inclinaison"),
        ({"nombre_satellites": "douze"}, "nombre entier"),
    ],
)
def test_simuler_refuse_les_entrees_invalides(modification, extrait_message):
    reponse = client.post("/api/simuler", json={**ETOILE, "n_tirages": TIRAGES_TEST, **modification})
    assert reponse.status_code == 422
    assert any(extrait_message in message for message in reponse.json()["detail"])


def test_simuler_refuse_un_json_invalide():
    reponse = client.post("/api/simuler", content="pas du json", headers={"Content-Type": "application/json"})
    assert reponse.status_code == 422


# ---------------------------------------------------------------------------
# POST /api/animation
# ---------------------------------------------------------------------------
def test_animation_rejoue_le_tirage_zero():
    reponse = client.post("/api/animation", json=ETOILE)
    assert reponse.status_code == 200
    donnees = reponse.json()

    # Même date de début et même nombre de navires que le tirage n° 0 de l'étude publiée
    ligne = premiere_ligne_csv("etoile_12_4_520km")
    assert donnees["date_debut"] == ligne["date_debut"]
    assert len(donnees["navires"]) == int(ligne["nombre_navires"])

    # Une semaine, 12 satellites sur 4 plans, tous en service
    assert donnees["duree_h"] == 168
    assert len(donnees["satellites"]) == 12
    assert sorted({s["plan"] for s in donnees["satellites"]}) == [0, 1, 2, 3]
    assert not any(s["en_panne"] for s in donnees["satellites"])
    # La trace commune couvre la semaine, même pour le satellite le plus en avance
    fin_trace_min = (len(donnees["trace"]["lat"]) - 1) * donnees["pas_affichage_s"] / 60
    assert len(donnees["trace"]["lat"]) == len(donnees["trace"]["lon"])
    assert fin_trace_min >= 168 * 60 + max(s["decalage_min"] for s in donnees["satellites"])

    # Empreinte : le champ de ±50° limite (5,94°), pas le masque de 10° (14,42°)
    assert donnees["rayon_empreinte_deg"] == pytest.approx(5.9448, abs=1e-4)
    assert donnees["rayon_masque_deg"] == pytest.approx(14.4157, abs=1e-4)


def test_animation_acces_coherents():
    donnees = client.post("/api/animation", json=ETOILE).json()
    duree_min = donnees["duree_h"] * 60
    zone = donnees["zone_vue"]["acces_min"]

    def dans_la_zone_vue(instant_min: float) -> bool:
        return any(debut <= instant_min < fin for debut, fin in zone)

    for navire in donnees["navires"]:
        for debut, fin in navire["acces_min"]:
            assert 0 <= debut < fin <= duree_min + donnees["pas_calcul_s"] / 60
            assert dans_la_zone_vue(debut)        # un navire vu ⇒ la zone est vue

    # Le trou maximal ne contient aucun instant où la zone est vue
    debut_trou, fin_trou = donnees["zone_vue"]["trou_max_min"]
    assert fin_trou > debut_trou
    assert not dans_la_zone_vue(debut_trou) and not dans_la_zone_vue((debut_trou + fin_trou) / 2)


def test_animation_navires_mobiles_et_imprevus():
    """Avec les options, les navires ont une route ; la date et les positions de départ ne changent pas."""
    fixes = client.post("/api/animation", json=ETOILE).json()
    mobiles = client.post("/api/animation", json={**ETOILE, "navires_mobiles": True, "imprevus": True}).json()
    assert fixes["date_debut"] == mobiles["date_debut"]
    for fixe, mobile in zip(fixes["navires"], mobiles["navires"], strict=True):
        assert len(fixe["etapes"]) == 1 and len(mobile["etapes"]) >= 2
        assert fixe["etapes"][0][:3] == mobile["etapes"][0][:3]      # instant, latitude, longitude de départ
        assert mobile["distance_km"] > fixe["distance_km"] == 0


def test_options_changent_les_resultats_et_l_empreinte():
    """Chaque combinaison d'options est une étude à part, avec sa propre empreinte."""
    corps = {**ETOILE, "n_tirages": TIRAGES_TEST}
    reponses = [client.post("/api/simuler", json={**corps, **options}).json() for options in
                ({}, {"navires_mobiles": True}, {"imprevus": True}, {"navires_mobiles": True, "imprevus": True})]
    assert len({r["empreinte"] for r in reponses}) == 4
    assert len({tuple(r["tirages"]["trou_max_p95_h"]) for r in reponses}) == 4


def test_cout_transmis():
    """Étoile 12/4 à 520 km : 12 × 10 × 1,12 + 4 × 15 = 194,4 M€ fictifs."""
    for chemin in ("/api/animation", "/api/simuler"):
        cout = client.post(chemin, json={**ETOILE, "n_tirages": TIRAGES_TEST}).json()["architecture"]["cout"]
        assert cout["total_meur"] == pytest.approx(194.4)
        assert cout["satellites_meur"] + cout["lancements_meur"] == pytest.approx(cout["total_meur"])


def test_animation_ignore_les_parametres_de_simulation():
    """La page envoie le même corps aux deux points d'entrée : tirages et délai sont ignorés ici."""
    reponse = client.post("/api/animation", json={**ETOILE, "n_tirages": 999, "delai_acces_h": 99})
    assert reponse.status_code == 200


def test_animation_refuse_une_constellation_incoherente():
    reponse = client.post("/api/animation", json={**ETOILE, "nombre_plans": 5})
    assert reponse.status_code == 422


# ---------------------------------------------------------------------------
# GET / : la page web est servie par la même application
# ---------------------------------------------------------------------------
def test_page_web_servie():
    reponse = client.get("/")
    assert reponse.status_code == 200
    assert "Simulateur de performance mission" in reponse.text
    for fichier in re.findall(r'(?:src|href)="([\w./-]+)"', reponse.text):
        assert client.get(f"/{fichier}").status_code == 200, fichier

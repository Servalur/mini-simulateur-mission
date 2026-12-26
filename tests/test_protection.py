"""Tests de la protection du serveur : cache, file de calcul, enveloppe par visiteur,
et comportement de l'API face à des demandes abusives (critère IHM-08).
"""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from simu_mission import api
from simu_mission.protection import CacheBorne, FileDeCalcul, LimiteDepassee, LimiteurParVisiteur, ServeurOccupe

client = TestClient(api.app)

# Architecture d'exemple légère (6 satellites) pour des calculs rapides
PETITE = {
    "nombre_satellites": 6, "nombre_plans": 3, "phasage": 1, "etalement_raan_deg": 360,
    "altitude_km": 520, "inclinaison": "heliosynchrone", "masque_elevation_deg": 10,
    "demi_angle_champ_deg": 50, "n_tirages": 2,
}


class HorlogeFactice:
    """Horloge réglable à la main : permet de tester une fenêtre de 10 min sans attendre."""

    def __init__(self):
        self.maintenant = 1000.0

    def __call__(self) -> float:
        return self.maintenant


@pytest.fixture(autouse=True)
def etat_propre():
    """Chaque test part de caches et d'enveloppes vides."""
    for objet in (api.cache_simulations, api.cache_animations, api.limiteur_simulations, api.limiteur_animations):
        objet.vider()
    yield


# ---------------------------------------------------------------------------
# Briques de protection.py
# ---------------------------------------------------------------------------
def test_cache_borne_oublie_le_moins_recent():
    cache = CacheBorne(taille_max=2)
    cache.ecrire("a", 1)
    cache.ecrire("b", 2)
    assert cache.lire("a") == 1          # « a » devient le plus récent
    cache.ecrire("c", 3)                 # le cache déborde : « b » est oublié
    assert cache.lire("b") is None
    assert (cache.lire("a"), cache.lire("c")) == (1, 3)


def test_limiteur_fenetre_glissante():
    horloge = HorlogeFactice()
    limiteur = LimiteurParVisiteur(enveloppe=100, fenetre_s=600, horloge=horloge)
    limiteur.consommer("1.2.3.4", 60)
    horloge.maintenant += 100
    limiteur.consommer("1.2.3.4", 40)               # 60 + 40 = 100 : encore accepté
    with pytest.raises(LimiteDepassee) as refus:
        limiteur.consommer("1.2.3.4", 10)           # 110 > 100 : refusé
    # La première demande (60) sort de la fenêtre 600 s après avoir été faite, soit dans 500 s
    assert refus.value.attente_s == pytest.approx(500)
    limiteur.consommer("5.6.7.8", 100)              # un autre visiteur a sa propre enveloppe
    horloge.maintenant += 500
    limiteur.consommer("1.2.3.4", 10)               # la demande de 60 est sortie de la fenêtre


def test_limiteur_refus_sans_debit():
    """Une demande refusée ne consomme rien : le visiteur n'est pas puni deux fois."""
    horloge = HorlogeFactice()
    limiteur = LimiteurParVisiteur(enveloppe=100, fenetre_s=600, horloge=horloge)
    limiteur.consommer("v", 90)
    for _ in range(5):
        with pytest.raises(LimiteDepassee):
            limiteur.consommer("v", 50)
    limiteur.consommer("v", 10)                     # il reste bien 10


def test_limiteur_memoire_bornee():
    """Des milliers d'adresses différentes ne font pas grossir la mémoire sans fin."""
    limiteur = LimiteurParVisiteur(enveloppe=10, fenetre_s=600, visiteurs_max=100)
    for i in range(1000):
        limiteur.consommer(f"10.0.{i // 256}.{i % 256}", 1)
    assert len(limiteur._historique) == 100


def test_file_de_calcul_refuse_au_dela_de_l_attente_max():
    """Un calcul tourne, une demande attend ; la suivante est refusée aussitôt."""
    file = FileDeCalcul(attente_max=1, delai_attente_s=5)
    debut_calcul, fin_calcul = threading.Event(), threading.Event()

    def calcul_long():
        debut_calcul.set()
        fin_calcul.wait(5)
        return "fini"

    premier = threading.Thread(target=file.executer, args=(calcul_long,))
    premier.start()
    debut_calcul.wait(5)
    second = threading.Thread(target=file.executer, args=(lambda: "second",))
    second.start()
    time.sleep(0.1)                                 # le second est maintenant en attente

    instant = time.perf_counter()
    with pytest.raises(ServeurOccupe):
        file.executer(lambda: "troisième")
    assert time.perf_counter() - instant < 0.5      # refus immédiat, sans attendre

    fin_calcul.set()
    premier.join(5)
    second.join(5)
    assert file.executer(lambda: "libre") == "libre"   # la file s'est vidée


def test_file_de_calcul_abandon_apres_delai():
    file = FileDeCalcul(attente_max=2, delai_attente_s=0.2)
    debut_calcul, fin_calcul = threading.Event(), threading.Event()
    occupant = threading.Thread(target=file.executer, args=(lambda: (debut_calcul.set(), fin_calcul.wait(5)),))
    occupant.start()
    debut_calcul.wait(5)
    with pytest.raises(ServeurOccupe):
        file.executer(lambda: None)                 # attend 0,2 s puis abandonne
    fin_calcul.set()
    occupant.join(5)


# ---------------------------------------------------------------------------
# API face à des demandes abusives
# ---------------------------------------------------------------------------
def test_api_enveloppe_epuisee_renvoie_429(monkeypatch):
    # Enveloppe réduite à 3 petites simulations (6 satellites × 2 tirages = 12 chacune)
    monkeypatch.setattr(api, "limiteur_simulations", LimiteurParVisiteur(enveloppe=36, fenetre_s=600))
    for masque in (10, 11, 12):
        assert client.post("/api/simuler", json={**PETITE, "masque_elevation_deg": masque}).status_code == 200
    reponse = client.post("/api/simuler", json={**PETITE, "masque_elevation_deg": 13})
    assert reponse.status_code == 429
    assert "réessayez dans" in reponse.json()["detail"][0]
    assert int(reponse.headers["Retry-After"]) > 0
    # Une configuration déjà calculée reste servie : le cache ne consomme pas l'enveloppe
    assert client.post("/api/simuler", json={**PETITE, "masque_elevation_deg": 10}).status_code == 200


def test_api_serveur_occupe_renvoie_503(monkeypatch):
    class FilePleine:
        def executer(self, _calcul):
            raise ServeurOccupe()

    monkeypatch.setattr(api, "file_de_calcul", FilePleine())
    reponse = client.post("/api/simuler", json=PETITE)
    assert reponse.status_code == 503
    assert reponse.headers["Retry-After"] == "10"


def test_api_requete_trop_volumineuse():
    reponse = client.post("/api/simuler", content=b"{" + b" " * 20_000 + b"}",
                          headers={"Content-Type": "application/json"})
    assert reponse.status_code == 413


def test_api_en_tetes_de_securite():
    for adresse in ("/", "/api/sante"):
        en_tetes = client.get(adresse).headers
        assert "frame-ancestors 'none'" in en_tetes["Content-Security-Policy"]
        assert en_tetes["X-Content-Type-Options"] == "nosniff"
        assert en_tetes["X-Frame-Options"] == "DENY"


def test_api_documentation_automatique_desactivee():
    for adresse in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(adresse).status_code == 404


def test_api_champs_inconnus_ignores_et_sans_effet():
    """Un champ ajouté par un attaquant n'est ni exécuté ni renvoyé."""
    reponse = client.post("/api/simuler", json={**PETITE, "commande": "__import__('os').system('ls')"})
    assert reponse.status_code == 200
    assert "commande" not in reponse.json()["architecture"]["parametres"]


def test_prechauffage_remplit_le_cache_sans_enveloppe():
    api.prechauffer()
    for architecture in api.contexte()["architectures"].values():
        assert api.cache_animations.lire(api.ParametresAnimation(**architecture.model_dump()).model_dump_json()) is not None
        parametres = api.ParametresSimulation(**architecture.model_dump())
        assert api.cache_simulations.lire(parametres.model_dump_json()) is not None

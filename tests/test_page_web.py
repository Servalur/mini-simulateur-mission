"""Tests de la page web : elle doit se suffire à elle-même (critère IHM-10).

Aucun appel à un autre site : ni la police, ni les bibliothèques, ni le fond de carte.
L'adresse IP des visiteurs n'est donc transmise à personne d'autre que l'hébergeur du site.
"""

import hashlib
import re
from pathlib import Path

from fastapi.testclient import TestClient

from simu_mission.api import DOSSIER_WEB, app
from simu_mission.verification import charger_exigences

RACINE = Path(__file__).resolve().parents[1]
EXTERNE = DOSSIER_WEB / "externe"

# Tous les fichiers écrits pour la page (les copies de externe/ sont contrôlées à part)
FICHIERS_PAGE = sorted(f.name for f in DOSSIER_WEB.iterdir() if f.suffix in {".html", ".js", ".css"})


def lire(fichier: str) -> str:
    """Contenu d'un fichier de la page."""
    return (DOSSIER_WEB / fichier).read_text(encoding="utf-8")


def test_aucune_adresse_exterieure():
    """La page, ses scripts et la feuille de style ne citent aucune adresse d'un autre site."""
    for fichier in FICHIERS_PAGE:
        assert re.findall(r"(?:https?:)?//[\w-]+\.[\w.-]+", lire(fichier)) == [], fichier


def test_tous_les_scripts_sont_charges():
    """Un script oublié dans index.html (ou cité mais absent) casserait la page sans prévenir."""
    charges = re.findall(r'<script src="([\w-]+\.js)"></script>', lire("index.html"))
    assert sorted(charges) == [f for f in FICHIERS_PAGE if f.endswith(".js")]
    assert charges[-1] == "app.js"   # le démarrage vient en dernier


def test_identifiants_utilises_par_les_scripts():
    """Chaque $("…") des scripts désigne un élément de la page, ou un élément créé par un script."""
    scripts = "".join(lire(f) for f in FICHIERS_PAGE if f.endswith(".js"))
    presents = re.findall(r'\bid="([\w-]+)"', lire("index.html"))
    assert len(presents) == len(set(presents))                  # aucun identifiant en double
    crees = re.findall(r'\bid="([\w-]+)"', scripts)
    cites = set(re.findall(r'\$\("([\w-]+)"\)', scripts))
    assert cites - set(presents) - set(crees) == set()


def test_chaque_terme_a_une_definition():
    """Chaque bouton « ? » de la page renvoie à une définition qui existe."""
    definis = set(re.findall(r"^  (\w+): \{$", lire("textes.js").split("const OBJECTIFS")[0], re.M))
    cites = set(re.findall(r'data-terme="(\w+)"', lire("index.html"))) | set(re.findall(r'terme: "(\w+)"', lire("textes.js")))
    assert cites and cites <= definis


def test_chaque_exigence_a_un_libelle():
    """Une exigence ajoutée au fichier YAML doit recevoir son titre en langage courant."""
    metriques = {e.metrique for e in charger_exigences(RACINE / "config" / "exigences.yaml")}
    assert metriques <= set(re.findall(r"^  (\w+): \{$", lire("textes.js").split("const OBJECTIFS")[1], re.M))


def test_fichiers_cites_par_la_page_presents():
    """Chaque fichier de externe/ cité par la page existe (sinon : page blanche ou carte vide)."""
    contenu = "".join(lire(f) for f in FICHIERS_PAGE)
    cites = set(re.findall(r"""["'(]externe/([\w.-]+)["')]""", contenu))
    assert cites == {"d3.min.js", "topojson-client.min.js", "land-110m.json", "atkinson-hyperlegible-next.woff2"}
    client = TestClient(app)
    for nom in cites:
        assert client.get(f"/externe/{nom}").status_code == 200


def test_copies_conformes_aux_empreintes():
    """Les copies n'ont pas été altérées : SHA-256 identiques à celles de LISEZMOI.md."""
    lignes = re.findall(r"^\| `([\w.-]+)` .*`([0-9a-f]{64})` \|$", (EXTERNE / "LISEZMOI.md").read_text(encoding="utf-8"), re.M)
    assert len(lignes) == 4
    for nom, empreinte in lignes:
        assert hashlib.sha256((EXTERNE / nom).read_bytes()).hexdigest() == empreinte, nom


def test_meme_regle_de_securite_dans_la_page_et_l_api():
    """La règle de la page (vitrine) et celle de l'API (direct) se limitent toutes deux au site."""
    page = re.search(r'Content-Security-Policy" content="([^"]+)"', lire("index.html"))
    entete = TestClient(app).get("/").headers["Content-Security-Policy"]
    regles_page = {r.strip() for r in page.group(1).split(";") if r.strip()}
    regles_api = {r.strip() for r in entete.split(";") if r.strip()}
    # frame-ancestors n'est reconnue par les navigateurs que dans un en-tête
    assert regles_api - regles_page == {"frame-ancestors 'none'"}
    assert regles_page <= regles_api

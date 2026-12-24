"""Tests de la page web : elle doit se suffire à elle-même (critère IHM-10).

Aucun appel à un autre site : ni la police, ni les bibliothèques, ni le fond de carte.
L'adresse IP des visiteurs n'est donc transmise à personne d'autre que l'hébergeur du site.
"""

import hashlib
import re

from fastapi.testclient import TestClient

from simu_mission.api import DOSSIER_WEB, app

EXTERNE = DOSSIER_WEB / "externe"


def test_aucune_adresse_exterieure():
    """La page, le script et la feuille de style ne citent aucune adresse d'un autre site."""
    for fichier in ("index.html", "app.js", "style.css"):
        contenu = (DOSSIER_WEB / fichier).read_text(encoding="utf-8")
        assert re.findall(r"(?:https?:)?//[\w-]+\.[\w.-]+", contenu) == [], fichier


def test_fichiers_cites_par_la_page_presents():
    """Chaque fichier de externe/ cité par la page existe (sinon : page blanche ou carte vide)."""
    contenu = "".join((DOSSIER_WEB / f).read_text(encoding="utf-8") for f in ("index.html", "app.js", "style.css"))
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
    page = re.search(r'Content-Security-Policy" content="([^"]+)"', (DOSSIER_WEB / "index.html").read_text(encoding="utf-8"))
    entete = TestClient(app).get("/").headers["Content-Security-Policy"]
    regles_page = {r.strip() for r in page.group(1).split(";") if r.strip()}
    regles_api = {r.strip() for r in entete.split(";") if r.strip()}
    # frame-ancestors n'est reconnue par les navigateurs que dans un en-tête
    assert regles_api - regles_page == {"frame-ancestors 'none'"}
    assert regles_page <= regles_api

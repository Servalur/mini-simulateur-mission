"""Empreinte de configuration : un identifiant court qui change dès qu'un paramètre change.

Elle figure dans chaque rapport et chaque réponse de l'API. Deux études de même
empreinte et de même graine donnent exactement les mêmes résultats.

Module séparé de rapport.py pour que l'API puisse l'utiliser sans charger
matplotlib (bibliothèque de figures, lente à importer et gourmande en mémoire).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

# Longueur de l'empreinte affichée : 12 caractères hexadécimaux (48 bits) suffisent
# pour distinguer des configurations sans encombrer les rapports
LONGUEUR_EMPREINTE = 12


def empreinte_configuration(chemins: list[Path], parametres: dict | None = None) -> str:
    """Empreinte SHA-256 des fichiers de configuration, et éventuellement de paramètres.

    Paramètres
    ----------
    chemins : fichiers qui définissent l'étude (scénario, système, exigences, registre, zone)
    parametres : paramètres qui ne viennent pas d'un fichier, par exemple une architecture
        réglée avec les curseurs de l'interface. None = fichiers seuls (ligne de commande),
        ce qui redonne exactement l'empreinte de la version 0.1.

    Retourne
    --------
    Les 12 premiers caractères hexadécimaux du condensat.
    """
    condensat = hashlib.sha256()
    for chemin in sorted(chemins):
        condensat.update(chemin.name.encode("utf-8"))
        condensat.update(chemin.read_bytes())
    if parametres is not None:
        # Écriture canonique (clés triées) : le même dictionnaire donne toujours les mêmes octets
        condensat.update(b"parametres.json")
        condensat.update(json.dumps(parametres, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return condensat.hexdigest()[:LONGUEUR_EMPREINTE]

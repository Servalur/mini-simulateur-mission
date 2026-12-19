"""Registre des hypothèses et contrôle de traçabilité.

Un simulateur ne vaut que ce que valent ses hypothèses. Chaque hypothèse citée
par le scénario, le système ou une exigence doit exister dans le registre ;
chaque hypothèse du registre doit être citée quelque part. Les écarts sont
signalés dans le rapport, comme dans une matrice de traçabilité.
"""

from __future__ import annotations

from pathlib import Path

import yaml


def charger_registre(chemin: str | Path) -> dict[str, dict]:
    """Lit le registre YAML et le renvoie sous forme de dictionnaire {identifiant: entrée}."""
    entrees = yaml.safe_load(Path(chemin).read_text(encoding="utf-8")) or []
    registre: dict[str, dict] = {}
    for entree in entrees:
        identifiant = str(entree["id"])
        if identifiant in registre:
            raise ValueError(f"Hypothèse en double dans le registre : {identifiant}.")
        registre[identifiant] = entree
    return registre


def verifier_tracabilite(references: dict[str, list[str]], registre: dict[str, dict]) -> list[str]:
    """Contrôle croisé entre les hypothèses citées et le registre.

    Paramètres
    ----------
    references : {source: [identifiants cités]}, par exemple {"scénario": ["H-010"]}
    registre : registre chargé par charger_registre

    Retourne
    --------
    Liste des anomalies, vide si la traçabilité est complète.
    """
    anomalies: list[str] = []
    for source, identifiants in references.items():
        for identifiant in identifiants:
            if identifiant not in registre:
                anomalies.append(f"{source} cite {identifiant}, absente du registre.")

    citees = {h for identifiants in references.values() for h in identifiants}
    for identifiant in registre:
        if identifiant not in citees:
            anomalies.append(f"{identifiant} figure au registre mais n'est citée nulle part.")
    return anomalies

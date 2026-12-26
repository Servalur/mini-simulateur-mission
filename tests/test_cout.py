"""Tests du coût fictif d'une constellation (hypothèse H-016)."""

from pathlib import Path

import pytest

from simu_mission.cout import BaremeCouts, charger_bareme, cout_constellation

FICHIER = Path(__file__).resolve().parents[1] / "config" / "couts.yaml"


def test_cas_calcule_a_la_main():
    """12 satellites sur 4 plans à 500 km : 12 × 10 × 1,1 + 4 × 15 = 132 + 60 = 192 M€."""
    cout = cout_constellation(charger_bareme(FICHIER), 12, 4, 500)
    assert cout.satellites_meur == pytest.approx(132)
    assert cout.lancements_meur == pytest.approx(60)
    assert cout.total_meur == pytest.approx(192)


def test_plus_grand_plus_haut_plus_cher():
    bareme = charger_bareme(FICHIER)
    reference = cout_constellation(bareme, 12, 4, 520).total_meur
    assert cout_constellation(bareme, 16, 4, 520).total_meur > reference   # plus de satellites
    assert cout_constellation(bareme, 12, 6, 520).total_meur > reference   # plus de lancements
    assert cout_constellation(bareme, 12, 4, 900).total_meur > reference   # plus haut


def test_prix_negatif_refuse(tmp_path):
    fichier = tmp_path / "couts.yaml"
    valeurs = {**{nom: 1 for nom in BaremeCouts.__dataclass_fields__}, "satellite_meur": -1}
    fichier.write_text("\n".join(f"{nom}: {valeur}" for nom, valeur in valeurs.items()), encoding="utf-8")
    with pytest.raises(ValueError):
        charger_bareme(fichier)

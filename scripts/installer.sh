#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Installation du simulateur sur une machine Linux (serveur, poste de travail…)
#
# Usage, depuis la racine du dépôt :
#     ./scripts/installer.sh
#
# Ce que fait le script :
#   1. vérifie que Python 3.10 ou plus récent est disponible ;
#   2. crée un environnement virtuel isolé dans .venv (rien n'est installé ailleurs) ;
#   3. installe le simulateur et ses dépendances ;
#   4. lance les tests pour confirmer que tout fonctionne.
# ---------------------------------------------------------------------------
set -euo pipefail   # arrêt immédiat à la première erreur

# Se placer à la racine du dépôt, quel que soit le dossier d'où le script est lancé
cd "$(dirname "$0")/.."

# --- 1. Vérification de Python ---------------------------------------------
if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 est introuvable. Sur Ubuntu : sudo apt install python3 python3-venv"
    exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || {
    echo "Python 3.10 ou plus récent est nécessaire (version trouvée : $(python3 --version))."
    exit 1
}

# --- 2. Environnement virtuel ----------------------------------------------
if [ ! -d .venv ]; then
    echo "Création de l'environnement virtuel .venv…"
    python3 -m venv .venv || {
        echo "Échec. Sur Ubuntu, installez le module venv : sudo apt install python3-venv"
        exit 1
    }
fi
source .venv/bin/activate

# --- 3. Installation ---------------------------------------------------------
echo "Installation du simulateur et de ses dépendances…"
pip install --quiet --upgrade pip
pip install --quiet -e ".[dev]"

# --- 4. Tests -----------------------------------------------------------------
echo "Lancement des tests…"
pytest -q

echo ""
echo "Installation terminée. Pour lancer l'étude de comparaison :"
echo "    ./scripts/lancer_comparaison.sh"

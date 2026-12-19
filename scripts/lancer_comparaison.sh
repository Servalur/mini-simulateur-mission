#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Lance l'étude de compromis entre les quatre architectures d'exemple.
#
# Usage, depuis la racine du dépôt :
#     ./scripts/lancer_comparaison.sh          # 200 tirages, comme dans le scénario (≈ 2 min)
#     ./scripts/lancer_comparaison.sh 20       # 20 tirages, pour un essai rapide
#
# Résultats : resultats/comparaison/comparaison.md, plus un sous-dossier par
# architecture (rapport de vérification, CSV des tirages, figure).
# ---------------------------------------------------------------------------
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -d .venv ]; then
    echo "Environnement absent : lancez d'abord ./scripts/installer.sh"
    exit 1
fi
source .venv/bin/activate

# Option : nombre de tirages passé en premier argument
OPTION_TIRAGES=()
if [ $# -ge 1 ]; then
    OPTION_TIRAGES=(--tirages "$1")
fi

python -m simu_mission.comparer \
    --scenario config/scenario_peche_illegale.yaml \
    --exigences config/exigences.yaml \
    --hypotheses config/hypotheses.yaml \
    --systemes config/systeme_walker_6_3_1.yaml \
               config/systeme_walker_12_3_1.yaml \
               config/systeme_walker_12_4_1.yaml \
               config/systeme_etoile_12_4.yaml \
    --sortie resultats/comparaison \
    "${OPTION_TIRAGES[@]}"

echo ""
echo "Tableau de comparaison : resultats/comparaison/comparaison.md"

"""Mini simulateur de performance mission (version 0.1).

Chaîne de calcul :
    scénario → orbitographie → visibilité → revisite → Monte Carlo → vérification des exigences

Chaque module correspond à une brique d'un simulateur de performance mission :
- scenario.py      : le besoin utilisateur traduit en données (zone, navires, période)
- systeme.py       : la solution évaluée (constellation, capteur)
- orbitographie.py : position des satellites au cours du temps
- visibilite.py    : quand un satellite voit-il un navire ?
- revisite.py      : métriques de couverture et de revisite pour un point
- monte_carlo.py   : répétition des tirages aléatoires
- statistiques.py  : intervalles de confiance
- verification.py  : verdict sur chaque exigence
- registre.py      : registre des hypothèses et contrôle de traçabilité
- rapport.py       : rapport de vérification, CSV et figure
- cli.py           : point d'entrée en ligne de commande (une architecture)
- comparer.py      : étude de compromis entre plusieurs architectures
- empreinte.py     : empreinte SHA-256 des configurations (reproductibilité)
- animation.py     : données de la carte animée sur 24 h (traces au sol, accès des navires)
- api.py           : API web (FastAPI) appelée par l'interface graphique (version 0.2)
- protection.py    : protection du serveur public (cache, file de calcul, limite par visiteur)
- web/             : page de l'interface (HTML, CSS, JavaScript ; aucun calcul)
"""

__version__ = "0.1.0"

# Consignes pour Claude Code

Ce fichier est lu automatiquement au début de chaque session Claude Code dans ce dépôt.
Il résume le contexte, les conventions et les décisions déjà prises.

## Le projet

Simulateur pédagogique de performance mission pour une constellation de satellites
d'écoute RF en orbite basse : couverture, revisite, boucle Monte Carlo, vérification
statistique des exigences et traçabilité des hypothèses. Il sert de vitrine de compétences
en ingénierie mission (descente du V : comparer des architectures ; remontée du V :
démontrer la conformité avec un niveau de confiance chiffré).

Méthode de travail : expliquer les choix simplement (le lecteur n'est pas forcément
développeur), proposer un plan avant les grosses modifications, avancer par petites
étapes vérifiables.

## Conventions de code (obligatoires)

- **Langue** : français pour les identifiants, les commentaires, les docstrings, les
  messages et la documentation.
- **Commentaires abondants** : expliquer chaque fonction, chaque variable non évidente et le
  rôle de chaque bloc de code. Les docstrings décrivent paramètres, unités et valeur de retour.
- **Unités explicites dans les noms** : `altitude_m`, `pas_s`, `delai_h`, `angle_rad`…
- **Tests** : chaque module a ses tests pytest, de préférence sur des valeurs de référence
  connues (formule fermée, cas calculé à la main). `pytest` doit rester vert avant chaque commit.
- **Pas de nombre magique** : les constantes physiques vont dans `constantes.py`.
- Python ≥ 3.10, annotations de type, `dataclasses`.

## Règles de conception à respecter

1. **Une seule source de calcul** : le paquet Python `simu_mission`. Une interface web ou un
   export ne refait jamais les calculs de son côté ; il appelle le paquet ou lit ses résultats.
   Seule tolérance : la page interpole entre deux points fournis par le paquet (trajectoire
   d'un satellite, route d'un navire), et `tests/test_animation.py` contrôle cette lecture.
2. **Besoin, solution et exigences séparés** : `config/scenario_*.yaml` (besoin),
   `config/systeme_*.yaml` (solution), `config/exigences.yaml`.
3. **Registre des hypothèses** : toute nouvelle hypothèse de modélisation est ajoutée à
   `config/hypotheses.yaml` et citée par le fichier qui la porte. Le rapport contrôle la traçabilité.
4. **Reproductibilité** : graine maîtresse, graine dérivée par tirage (`SeedSequence`),
   empreinte SHA-256 des configurations dans chaque rapport. Ne pas casser ces mécanismes.
   Une option aléatoire nouvelle reçoit son propre générateur (`[graine, n]`, voir
   `monte_carlo.py`) : l'activer ne doit pas changer les autres tirages.
5. **Verdict à trois états** (conforme, non conforme, indéterminé), calculé sur la borne
   défavorable d'un intervalle de confiance unilatéral.
6. **Données fictives uniquement** : zone inventée, navires tirés au hasard, constellations
   génériques, méthodes publiées. Jamais de constellation réelle identifiée, d'émetteurs
   militaires ni de données AIS nominatives. Le dépôt est public.

## Architecture actuelle (version 0.2)

```
config/            scénario, systèmes, exigences, registre des hypothèses, coûts, zone GeoJSON
src/simu_mission/  orbitographie (J2 analytique, Walker), visibilite, revisite, scenario,
                   systeme, monte_carlo, statistiques, verification, registre, rapport,
                   navires (routes) et imprevus (pannes, passages ratés) : deux options,
                   cout (barème fictif),
                   cli (une architecture), comparer (étude de compromis),
                   empreinte, animation, api (FastAPI) et protection (site public),
                   web/ (page de l'interface : d3, aucun calcul ; rôle de chaque script en
                   tête de web/commun.js, textes et définitions dans web/textes.js),
                   web/externe/ (police, d3, fond de carte : copies à ne pas modifier)
tests/             143 tests, dont test_non_regression (premiers tirages = exemples publiés)
                   et test_protection (demandes abusives)
.github/workflows/ tests.yml (à chaque envoi), vitrine.yml (GitHub Pages, branche main)
exemples/          résultats de l'étude de compromis à 4 architectures
scripts/           installer.sh, lancer_comparaison.sh, exporter_vitrine.py (écrit site/,
                   version statique de la page avec résultats précalculés, non versionnée)
```

## Commandes utiles

```bash
./scripts/installer.sh              # environnement .venv + dépendances + tests
source .venv/bin/activate
pytest -q                           # tests
./scripts/lancer_comparaison.sh 20  # étude de compromis rapide (20 tirages)
python scripts/exporter_vitrine.py --tirages 10   # vitrine statique, essai rapide (1 min)
```

## Résultats et leçons déjà établis

- Doubler les satellites dans les mêmes plans divise la revisite moyenne par deux mais
  laisse le trou maximal inchangé : il dépend du nombre de créneaux horaires de passage,
  donc du nombre de plans.
- Pour des orbites quasi polaires, deux plans séparés de 180° en nœud ascendant passent aux
  mêmes heures locales : 4 plans en Walker delta (360°) font pire que 3 plans. Les mêmes
  4 plans en Walker étoile (180°) satisfont toutes les exigences.
- Plus généralement, avec un nombre impair de plans, étoile et delta se valent ; avec un
  nombre pair, le delta perd la moitié de ses créneaux.
- Sans imprévus, seul l'aléa géométrique est simulé : les intervalles de confiance sont très
  étroits. Avec 5 % de pannes et 90 % de détection, l'étoile 12/4/1 ne suffit plus.
- Faire bouger les navires (2 à 12 nœuds) ne change presque rien : 3 constellations sur 176
  changent de verdict.
- Dans la grille de la vitrine, 52 constellations sur 176 satisfont tout sans imprévus (la moins
  chère : étoile 8/4/1 à 520 km), 8 seulement avec imprévus.

## Environnement d'exécution

- Ce dépôt est **public** : n'y écrire aucune information personnelle (nom, métier, adresse
  e-mail) ni aucun détail sur les serveurs qui l'hébergent (fournisseur, adresse, autres
  services, ressources). Ces informations restent hors du dépôt.
- La page ne charge rien depuis un autre site (pas de CDN ni de Google Fonts) : toute
  bibliothèque ajoutée va dans `web/externe/`, avec sa licence et son empreinte.
- L'interface web est servie derrière un proxy HTTPS ; l'API écoute seulement en local
  (127.0.0.1). Le calcul est borné (un calcul à la fois, file d'attente courte, budget
  satellites × tirages, limite de calculs par visiteur, cache) : un site public ne doit pas
  pouvoir monopoliser le processeur.
- Une étude de 200 tirages prend 2 à 3 s par architecture de 12 satellites sur une machine
  récente, 8 à 10 s avec les deux options : l'interface propose 20 tirages par défaut. Cette
  vitesse vient du préfiltre de `visibilite.py`, qui écarte les instants où aucun satellite
  n'est proche de la zone sans changer le résultat (testé).
- L'export complet de la vitrine (176 constellations, 4 conditions, 200 tirages) prend environ
  20 min sur 8 cœurs et pèse 111 Mo ; la publication sur GitHub prend environ 26 min. Ajouter une
  valeur à `GRILLE` allonge d'autant la publication et alourdit le site.

## Interface : règles d'écriture

- Le visiteur ne connaît rien au sujet et doit pouvoir jouer en moins de deux minutes : mots
  courants, durées en « 3 h 13 », pourcentages, tout terme technique défini dans `textes.js`.
- Vert : du bon côté de la limite. Rouge : du mauvais côté. Ambre : impossible de trancher. Un
  symbole ou un mot accompagne toujours la couleur. Les orbites sont en bleu-violet.
- Vérifier chaque changement sur ordinateur et à 375 px de large, dans les deux modes.

## Prochaine étape

Module « détection RF » (version 0.3) : remplacer la probabilité de détection fixe de
`imprevus.py` par un bilan de liaison. Interface : voir `docs/specification_interface_web.md`.
Feuille de route complète : section « Feuille de route » du README.

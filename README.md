# Mini simulateur de performance mission

[![tests](https://github.com/Servalur/mini-simulateur-mission/actions/workflows/tests.yml/badge.svg)](https://github.com/Servalur/mini-simulateur-mission/actions/workflows/tests.yml)

Simulateur pédagogique de performance mission pour une constellation de satellites
d'écoute RF en orbite basse : **couverture, revisite, boucle Monte Carlo et vérification
statistique des exigences**, avec traçabilité des hypothèses.

Il reproduit, en simplifié, la démarche d'un simulateur mission :
- **descente du V** : comparer des architectures pour en déduire des spécifications ;
- **remontée du V** : démontrer la conformité aux exigences avec un niveau de confiance chiffré.

> Toutes les données sont **fictives** : zone inventée en haute mer, navires tirés au hasard,
> constellations génériques, seuils d'exigences illustratifs. Aucun système réel n'est modélisé.

---

## Voir la simulation dans le navigateur

**[Ouvrir la démonstration en ligne](https://servalur.github.io/mini-simulateur-mission/)** : rien à
installer. Une visite guidée d'une minute présente les idées principales, puis on règle sa
constellation avec des curseurs et on voit aussitôt si les objectifs sont atteints.

- **Simulateur** : carte animée sur une semaine, zone verte quand elle est surveillée et rouge
  quand elle ne l'est plus, navires que l'on peut choisir et suivre un par un, objectifs en
  vert ou en rouge, coût fictif de la constellation.
- **Conditions** : navires immobiles ou en mouvement, avec ou sans imprévus (satellites en
  panne, passages ratés).
- **Comprendre** : à quoi servent plusieurs satellites, différence entre Walker étoile et Walker
  delta (schémas animés), vocabulaire.
- **Monte Carlo** : de quel côté de la limite tombe chaque semaine simulée, et a-t-on simulé
  assez de semaines pour conclure.
- **Comparaison** : coût et plus long trou de 176 constellations, pour chercher la moins chère
  qui suffit.

Ces 176 constellations sont calculées à l'avance, chacune dans quatre conditions : bouger un
curseur ne fait que lire un fichier. La même page peut aussi calculer en direct, avec des
réglages libres (champ de l'antenne, masque, délai utile, nombre de tirages…). Elle se lance en local :

```bash
pip install -e ".[web]"
uvicorn simu_mission.api:app --port 8030     # puis ouvrir http://localhost:8030
```

---

## Résultat d'exemple : quatre architectures face au même besoin

Scénario : surveillance d'une zone fictive de l'Atlantique tropical ; un navire doit être vu
dans les 3 h. 200 tirages Monte Carlo, **les mêmes pour toutes les architectures**.

| Architecture | MIS-001 revisite moy. ≤ 3 h | MIS-002 vu en 3 h ≥ 0,95 | MIS-003 trou max P95 ≤ 4 h | MIS-004 temps de réponse ≤ 1,75 h |
|---|---|---|---|---|
| Walker delta 6/3/1 | ❌ 3,92 | ❌ 0,765 | ❌ 4,26 | ❌ 1,96 |
| Walker delta 12/3/1 | ✅ 1,94 | ❌ 0,859 | ❔ 4,00 | ✅ 1,59 |
| Walker delta 12/4/1 | ✅ 2,68 | ❌ 0,586 | ❌ 5,65 | ❌ 2,55 |
| Walker étoile 12/4/1 | ✅ 1,95 | ✅ 0,999 | ✅ 3,22 | ✅ 1,23 |

Ce que l'étude fait apparaître :

1. **Doubler les satellites dans les mêmes plans** (6/3/1 → 12/3/1) divise la revisite moyenne
   par deux, mais laisse le trou maximal vers 4 h. Ce trou est fixé par le nombre de créneaux
   horaires de passage distincts dans la journée, donc par le nombre de plans, pas de satellites.
2. **Ajouter un plan en Walker delta dégrade tout.** Pour des orbites quasi polaires, deux plans
   séparés de 180° en nœud ascendant survolent un point aux mêmes heures locales (l'un en
   montant, l'autre en descendant). Quatre plans répartis sur 360° ne donnent donc que quatre
   créneaux distincts, contre six avec trois plans.
3. **Les mêmes quatre plans répartis sur 180° (Walker étoile)** donnent huit créneaux et
   satisfont toutes les exigences, avec le même nombre de satellites.
4. Le 12/3/1 est **indéterminé** sur MIS-003 : il tombe pile sur le seuil. Ajouter des tirages
   resserrera l'intervalle, mais le vrai message est l'absence de marge de conception.

Les rapports complets sont dans `exemples/comparaison/`.

---

## Structure du dépôt

```
mini-simulateur-mission/
├── config/                          # tout ce qui définit une étude (versionné)
│   ├── scenario_peche_illegale.yaml #   le BESOIN : zone, navires, période, cas d'usage, Monte Carlo
│   ├── systeme_*.yaml               #   les SOLUTIONS évaluées : constellation et capteur
│   ├── exigences.yaml               #   les EXIGENCES : métrique, seuil, confiance, méthode
│   ├── hypotheses.yaml              #   le REGISTRE des hypothèses (source, statut)
│   ├── couts.yaml                   #   barème de coûts, fictif, pour comparer les solutions
│   └── zones/zone_fictive_atlantique.geojson
├── src/simu_mission/
│   ├── constantes.py                # constantes physiques (WGS84, J2, temps)
│   ├── orbitographie.py             # orbites circulaires, dérive J2, Walker, rotation terrestre
│   ├── systeme.py                   # chargement d'une architecture
│   ├── scenario.py                  # chargement du besoin, tirages équirépartis en surface
│   ├── visibilite.py                # masque d'élévation et champ de l'antenne
│   ├── revisite.py                  # accès, revisite, trou maximal, temps de réponse
│   ├── navires.py                   # option : route de chaque navire en mouvement
│   ├── imprevus.py                  # option : satellites en panne et passages ratés
│   ├── cout.py                      # coût fictif d'une constellation
│   ├── monte_carlo.py               # boucle de tirages reproductibles
│   ├── statistiques.py              # Clopper-Pearson et bootstrap
│   ├── verification.py              # verdict à trois états et marge
│   ├── registre.py                  # contrôle de traçabilité des hypothèses
│   ├── rapport.py                   # rapport Markdown, CSV, figure
│   ├── cli.py                       # évaluation d'une architecture
│   ├── comparer.py                  # étude de compromis entre architectures
│   ├── empreinte.py                 # empreinte SHA-256 de la configuration
│   ├── animation.py                 # une semaine de trajectoires, de routes et d'accès, pour la carte
│   ├── api.py                       # API web (FastAPI) : traduit, ne calcule rien
│   ├── protection.py                # limites de calcul pour un site public
│   └── web/                         # page de l'interface (d3), sans aucun calcul ni appel extérieur
├── scripts/exporter_vitrine.py      # démonstration en ligne : résultats précalculés
├── tests/                           # 143 tests, dont des valeurs de référence connues
└── exemples/comparaison/            # résultats de l'étude ci-dessus
```

Le besoin (scénario), la solution (système) et les exigences sont dans des fichiers séparés :
on peut ainsi confronter plusieurs architectures au même besoin, ce qui est la base d'une
étude de compromis.

---

## Démarrage rapide (Linux)

Python 3.10 ou plus récent. Trois commandes suffisent :

```bash
git clone https://github.com/Servalur/mini-simulateur-mission.git
cd mini-simulateur-mission
./scripts/installer.sh            # environnement isolé + dépendances + tests
./scripts/lancer_comparaison.sh   # étude complète (≈ 10 s), ou « … 20 » pour 20 tirages
```

Pour récupérer les dernières modifications plus tard : `git pull`.

Sous Windows, sans les scripts :

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
```

## Utilisation détaillée

**Évaluer une architecture :**

```bash
python -m simu_mission \
    --scenario config/scenario_peche_illegale.yaml \
    --systeme config/systeme_etoile_12_4.yaml \
    --exigences config/exigences.yaml \
    --hypotheses config/hypotheses.yaml \
    --sortie resultats/etoile_12_4
```

**Comparer plusieurs architectures** (quelques secondes par architecture) :

```bash
python -m simu_mission.comparer \
    --scenario config/scenario_peche_illegale.yaml \
    --exigences config/exigences.yaml \
    --hypotheses config/hypotheses.yaml \
    --systemes config/systeme_walker_6_3_1.yaml config/systeme_walker_12_3_1.yaml \
               config/systeme_walker_12_4_1.yaml config/systeme_etoile_12_4.yaml \
    --sortie resultats/comparaison
```

Options utiles : `--tirages 20` pour un essai rapide, `--graine 123` pour changer de tirages,
`--navires-mobiles` pour faire bouger les navires, `--imprevus` pour simuler des pannes et des
passages ratés.

**Produire la démonstration en ligne** (faite automatiquement à chaque envoi sur `main`) :

```bash
python scripts/exporter_vitrine.py               # environ 20 min ; « --tirages 10 » pour un essai (1 min)
python -m http.server 8032 --directory site      # puis ouvrir http://localhost:8032
```

**Lancer les tests :**

```bash
pytest
```

---

## La méthode de Monte Carlo

Une étude répète le même scénario un grand nombre de fois (200 par défaut). À chaque
**tirage**, les éléments incertains sont tirés au hasard :

| Élément tiré au hasard | Pourquoi |
|---|---|
| Date de début de la fenêtre | Elle fixe l'orientation de la Terre sous la constellation, donc l'heure et la position des passages |
| Nombre de navires et positions dans la zone | Le résultat ne doit pas dépendre d'un placement particulier |
| Instant où chaque navire devient intéressant | Pour l'exigence « vu dans le délai » : un essai de Bernoulli par navire |
| Route de chaque navire (option) | Vérifier que supposer les navires immobiles ne fausse pas le résultat |
| Satellites en panne et passages ratés (option) | Une constellation sans marge ne résiste pas à un imprévu |

Pour un tirage donné, tout le reste est déterministe : orbites, visibilité, métriques.
Les 200 résultats sont ensuite agrégés en une **estimation** et un **intervalle de confiance**,
qui fondent le verdict de chaque exigence.

Sans les options, seul l'aléa géométrique est simulé. Une constellation héliosynchrone
reproduit presque le même motif chaque jour, donc les tirages diffèrent peu et les intervalles
sont très étroits. Les imprévus changent la donne : les semaines ne se ressemblent plus, et la
même constellation étoile 12/4/1 passe de quatre objectifs atteints à deux. La méthode prendra
tout son poids avec les modules suivants : bruit de mesure, dérive des émetteurs, pannes de stations.

Pour la géométrie seule, une alternative classique est un balayage déterministe (grille de
points × pas de temps). Le Monte Carlo a été retenu parce qu'il accueille ces nouveaux aléas
sans changer d'architecture.

## Lire le rapport

Chaque exigence reçoit un verdict à **trois états**, calculé sur un intervalle de confiance
unilatéral :

| Verdict | Condition (exigence « ≤ seuil ») |
|---|---|
| **CONFORME** | la borne haute de l'intervalle est sous le seuil |
| **NON CONFORME** | même la borne basse dépasse le seuil |
| **INDÉTERMINÉ** | le seuil est dans l'intervalle : plus de tirages, ou modifier le système |

La **marge** est mesurée depuis la borne défavorable : positive, c'est la marge disponible ;
négative, c'est le manque.

Deux méthodes d'intervalle :
- **bootstrap par tirage** pour les moyennes : on rééchantillonne les tirages, qui sont
  indépendants entre eux ;
- **Clopper-Pearson** pour les proportions, comme dans une démonstration de fiabilité. Il suppose
  des essais indépendants, or les navires d'un même tirage partagent la même géométrie :
  l'intervalle est donc optimiste, et le rapport le signale.

---

## Choix de modélisation

| Sujet | Choix | Justification |
|---|---|---|
| Orbites | Circulaires, dérives séculaires J2 analytiques | Vectorisé, rapide en Monte Carlo, chaque formule se justifie |
| Héliosynchronisme | Inclinaison calculée depuis la précession J2 | Contrôle : 97,4° à 500 km |
| Rotation terrestre | Angle de rotation de la Terre (IAU 2000), UTC ≈ UT1 | Écart < 0,9 s, négligeable |
| Navires | Tirés uniformément **en surface** (sin(latitude) uniforme) | Un tirage uniforme en latitude biaise la couverture |
| Revisite | Intervalle entre débuts d'accès | Définition écrite, car elle varie selon les outils |
| Trou maximal | Inclut les trous tronqués en bord de fenêtre | Minorants des vrais trous, documentés |
| Temps de réponse | Attente jusqu'au prochain accès, données censurées exclues | Pas d'attente inventée après le dernier accès |

## Reproductibilité

- Une **graine maîtresse** dans le scénario ; chaque tirage reçoit sa propre graine dérivée
  (`numpy.random.SeedSequence`), donc un tirage isolé peut être rejoué.
- Une **empreinte SHA-256** des fichiers de configuration figure dans chaque rapport : si un
  seul caractère change, l'empreinte change.
- Les comparaisons utilisent les **mêmes tirages** pour toutes les architectures (nombres
  aléatoires communs) : les écarts viennent de l'architecture, pas du hasard.

## Limites actuelles

- Pas de bilan de liaison : un passage visible vaut une détection, sauf avec l'option « imprévus »,
  où la probabilité de détection est fixée d'avance et non calculée.
- Pas de traînée, pas de maintien à poste, orbites strictement circulaires.
- Navires répartis uniformément, immobiles par défaut. En mouvement, ils suivent des trajets
  tirés au sort, qui n'imitent aucune activité de pêche réelle.
- Coûts inventés : ils servent à classer des constellations, pas à les chiffrer.
- Pas de segment sol : la latence de livraison n'est pas évaluée.
- Pas de temps : les accès plus courts que 30 s peuvent être manqués.

## Feuille de route

| Version | Contenu |
|---|---|
| 0.2 | **Interface web** : carte animée, suivi d'un navire, objectifs en direct, explications, démonstration en ligne |
| 0.3 | Module **détection RF** : bilan de liaison, diagramme du radar, probabilité de détection |
| 0.4 | Module **géolocalisation** Doppler mono-passage, ellipses d'erreur, courbe en baignoire |
| 0.5 | Module **segment sol** : fenêtres de contact, mémoire de bord, latence de livraison |
| 0.6 | **Programmation** sous contraintes (allocation des antennes, choix des zones) |
| — | Étude de sensibilité (Morris, Sobol) pour classer les hypothèses du registre |
| — | Propagation SGP4 (Skyfield) ou Orekit pour exploiter des éphémérides réelles |

## Précautions

Le dépôt reste volontairement générique : zone fictive, flotte fictive, constellations
génériques, méthodes publiées. Il ne contient ni analyse de constellation réelle, ni
scénario visant des émetteurs militaires, ni données AIS nominatives.

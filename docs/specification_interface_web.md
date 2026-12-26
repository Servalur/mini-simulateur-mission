# Spécification : interface web et visualisation (version 0.2)

## Objectif

Rendre la simulation tangible : changer les paramètres d'une architecture, voir les
satellites survoler la zone, voir les navires être observés puis perdus de vue, et voir les
verdicts des exigences changer en direct.

**Objectif d'usage** : en moins de deux minutes, une personne qui ne connaît rien au sujet
comprend les idées importantes et change elle-même des réglages pour jouer avec.

## Principes

1. **Le paquet Python reste la seule source de calcul.** L'interface ne recalcule rien.
2. **Interface découplée des données** : la même page fonctionne
   - en mode **direct**, alimentée par l'API du serveur ;
   - en mode **vitrine**, alimentée par des fichiers JSON calculés à l'avance (GitHub Pages).
3. **Sobre, lisible, adaptée au téléphone** : une couleur par signification, pas de décor.
   Vert : du bon côté de la limite. Rouge : du mauvais côté. Ambre : impossible de trancher.
   Un symbole ou un mot double toujours la couleur.
4. **Site public, calcul borné** : le site est accessible à tous ; personne ne doit pouvoir
   monopoliser le processeur du serveur ni y exécuter autre chose que les calculs prévus.
5. **Langage courant d'abord** : durées en « 3 h 13 », pourcentages, phrases de conclusion.
   Chaque terme technique est défini une seule fois (`web/textes.js`) et cette définition
   s'ouvre au survol, au clavier ou au toucher. Les détails techniques restent accessibles.

## 1. API (FastAPI)

Nouveau module `src/simu_mission/api.py`. Dépendances à ajouter : `fastapi`, `uvicorn`
(groupe optionnel `web` dans `pyproject.toml`).

| Point d'entrée | Rôle |
|---|---|
| `GET /api/sante` | Vérification que le service répond |
| `GET /api/configurations` | Scénario par défaut, architectures disponibles, exigences, registre des hypothèses |
| `POST /api/simuler` | Paramètres d'architecture → verdicts, métriques par tirage, courbe de convergence |
| `POST /api/animation` | Paramètres d'architecture → données d'animation sur une semaine |
| `GET /` | Sert l'interface statique |

Paramètres d'architecture acceptés : nombre de satellites, nombre de plans, phasage,
étalement en ascension droite (180 ou 360), altitude (km), inclinaison (« heliosynchrone »
ou degrés), masque d'élévation, demi-angle du champ, délai utile, nombre de tirages
(20 par défaut, 200 au maximum), et deux options : navires en mouvement, imprévus. Valider les entrées (Walker : t multiple de p, 0 ≤ f < p).

Refactorisation nécessaire : extraire de `charger_systeme` une fonction
`construire_systeme(parametres: dict) -> Systeme`, utilisée à la fois par le chargement YAML
et par l'API. Même chose pour remplacer le délai utile du scénario.

### Réponse de `/api/simuler`

- verdicts : identifiant, libellé, seuil, sens, estimation, bornes, marge, statut ;
- valeurs par tirage de chaque métrique ;
- **convergence** : pour chaque métrique, estimation cumulée et bornes après 1, 2, … n tirages ;
- résumé de l'architecture, coût fictif et empreinte de configuration.

### Réponse de `/api/animation`

La semaine animée est le premier tirage de l'étude (même date, mêmes navires, mêmes imprévus) :
- **trajectoire de référence** au pas de 60 s, et pour chaque satellite une avance (minutes) et
  un écart de longitude (degrés). Tous les satellites d'une constellation Walker décrivent la
  même trajectoire : `latitude(t) = lat_ref(t + avance)` et
  `longitude(t) = lon_ref(t + avance) + écart`. C'est exact, et 24 fois plus léger ;
- satellites en panne, avec l'option « imprévus » ;
- **rayon de l'empreinte au sol** (angle au centre de la Terre, en degrés), pris comme le plus
  petit des deux angles suivants :
  - masque d'élévation ε : λ = arccos(R·cos ε / (R + h)) − ε
  - champ de demi-angle η : λ = arcsin((R + h)/R · sin η) − η
- navires : points de passage de leur route (instant, position, vitesse, cap), accès
  (intervalles [début, fin] en minutes), nombre d'accès, plus long trou, distance parcourue ;
- zone : union des accès et plus long trou, puis accès et plus long trou de chaque case de 1° ;
- coût fictif.

## 2. Interface (page statique)

Dossier `src/simu_mission/web/` : `index.html`, `style.css` et un script par partie de la page
(liste en tête de `commun.js`). Bibliothèques : d3 (carte, graphiques) et topojson + world-atlas
(côtes, échelle 110m). Elles sont servies par le site, comme la police (`web/externe/`) : le
navigateur ne contacte aucun autre serveur. Pas de framework lourd. Code JavaScript commenté en
français, comme le Python.

### Onglet Simulateur

- **Réglages** : nombre d'orbites, satellites par orbite, étoile ou delta, altitude, navires en
  mouvement, imprévus. En vitrine, bouger un réglage affiche aussitôt le résultat. En direct,
  des réglages avancés s'ajoutent (phasage, inclinaison, masque, champ, délai utile, nombre de
  semaines) et un bouton lance le calcul.
- **Carte animée** (projection équirectangulaire centrée sur la zone, zoom possible vers le
  monde entier) : satellites, ce qu'ils voient, et une couleur commune aux navires et à la zone
  selon l'âge de l'information : vert vif « vu en ce moment », vert clair « vu dans le délai
  utile », rouge « pas vu depuis plus longtemps ». La zone peut aussi montrer le bilan de la semaine.
- **Navire suivi** : choisi au toucher ou dans une liste ; route de la semaine, état, prochain
  passage, vitesse, cap, nombre de passages, plus long trou. La carte peut rester centrée sur lui.
- **Calendrier** : une ligne par jour, passages en vert, plus long trou hachuré, instant courant.
- **Objectifs** : nombre d'objectifs atteints, coût, puis une carte verte, rouge ou ambre par
  exigence, avec la valeur, l'écart à la limite et l'évolution depuis le réglage précédent. Sur
  téléphone, le bilan reste visible en bas de l'écran.
- **Visite guidée** en cinq étapes, ouverte à la première venue. Elle fait changer un réglage
  (delta → étoile) qui met les quatre objectifs au vert.

### Autres onglets

- **Comprendre** : pourquoi plusieurs satellites, Walker étoile et Walker delta côte à côte
  (orbites vues du pôle, numérotées, avec une flèche d'un demi-tour ou d'un tour complet, et
  heures de passage, pour 2 à 6 orbites), principe du Monte Carlo, vocabulaire. Préciser que la
  rotation porte sur l'orientation des orbites : chaque satellite fait toujours un tour complet.
- **Monte Carlo** : pour chaque objectif, « meilleur » ou « moins bon » que la limite, répartition
  des semaines et convergence, sur fond vert et rouge de part et d'autre de la limite.
- **Comparaison** : coût et plus long trou des constellations ; la moins chère qui suffit est
  cachée derrière un bouton. Tableau des quatre exemples.
- **Hypothèses** : registre, avec les hypothèses « à confirmer » mises en évidence.

## 3. Déploiement sur le serveur

- Commande de lancement : `uvicorn simu_mission.api:app --host 127.0.0.1 --port <port>
  --proxy-headers --forwarded-allow-ips 127.0.0.1` (l'API n'écoute qu'en local).
- Proxy HTTPS (Caddy) devant l'API : certificat automatique, compression, en-têtes de
  sécurité, taille maximale des requêtes.
- Pare-feu : seuls les ports HTTPS (et SSH, par clé) sont ouverts.
- Service permanent : modèle de fichier `deploiement/simu-mission.service` (systemd),
  redémarrage automatique, utilisateur non privilégié, bac à sable (système de fichiers en
  lecture seule, pas d'élévation de privilèges), plafonds de processeur et de mémoire.
- Protection du calcul dans l'API : un calcul à la fois, file d'attente courte, budget
  satellites × tirages par demande, nombre de calculs limité par visiteur, cache des résultats.

## 4. Vitrine publique (GitHub Pages)

- Script `scripts/exporter_vitrine.py` : calcule les réponses `simuler` et `animation` pour toutes
  les positions des curseurs (`GRILLE` : 176 constellations, dont les quatre exemples), dans
  quatre conditions (avec ou sans navires mobiles, avec ou sans imprévus), et les écrit en JSON.
- L'interface détecte l'absence d'API et passe en mode vitrine : les curseurs parcourent cette grille.
- Déploiement par une action GitHub (`actions/deploy-pages`) depuis un dossier `site/` généré.
- Lien vers la vitrine en tête du README.

## 5. Tests

- API : `fastapi.testclient` sur chaque point d'entrée, y compris les entrées invalides.
- Rayon d'empreinte : contrôle des deux formules sur des cas calculés à la main.
- Export vitrine : chaque position des curseurs a ses fichiers, les JSON se relisent, et les
  quatre exemples redonnent les résultats publiés.
- Animation : décalages des satellites exacts, accès dessinés identiques à ceux de l'étude.
- Page : identifiants, définitions et scripts cités existent.
- L'intégration continue existante doit rester verte.

## 6. Critères d'acceptation

| ID | Critère |
|---|---|
| IHM-01 | Depuis un téléphone, la page s'ouvre en moins de 3 s |
| IHM-02 | Passer de Walker delta 12/4/1 à étoile 12/4 met à jour les verdicts sans recharger la page |
| IHM-03 | L'animation d'une semaine tourne de façon fluide, l'instant courant est synchronisé entre carte et calendrier |
| IHM-04 | Les résultats affichés pour une configuration d'exemple sont identiques à ceux du rapport en ligne de commande (même graine) |
| IHM-05 | Le service redémarre seul après un redémarrage du serveur |
| IHM-06 | La vitrine GitHub Pages fonctionne sans le serveur |
| IHM-07 | Seul le proxy HTTPS est joignable depuis Internet ; le port de l'API ne l'est pas |
| IHM-08 | Un même visiteur ne peut pas enchaîner les calculs au-delà de la limite fixée ; une rafale de demandes est refusée sans ralentir les autres services du serveur |
| IHM-09 | Le dépôt et le site ne contiennent aucune information personnelle ni aucun détail sur l'hébergement |
| IHM-10 | Ouvrir la page ne provoque aucune requête vers un autre site (police et bibliothèques comprises) |
| IHM-11 | La visite guidée se lit en une minute et aboutit à un changement de réglage qui met tous les objectifs au vert |
| IHM-12 | On peut choisir un navire, le suivre sur la carte et connaître sa route et ses passages pendant toute la semaine |
| IHM-13 | Dans l'onglet Monte Carlo, on voit sans lire de chiffre si l'objectif est atteint |

## Hors périmètre de la version 0.2

Globe 3D, comptes utilisateurs, sauvegarde des études, jeu de stratégie, modules détection RF / géolocalisation /
segment sol (versions suivantes, chacun ajoutera son panneau dans l'interface).

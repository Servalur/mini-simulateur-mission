# Spécification : interface web et visualisation (version 0.2)

## Objectif

Rendre la simulation tangible : changer les paramètres d'une architecture, voir les
satellites survoler la zone, voir les navires être observés puis « vieillir », et voir les
verdicts des exigences changer en direct.

## Principes

1. **Le paquet Python reste la seule source de calcul.** L'interface ne recalcule rien.
2. **Interface découplée des données** : la même page fonctionne
   - en mode **direct**, alimentée par l'API du serveur ;
   - en mode **vitrine**, alimentée par des fichiers JSON calculés à l'avance (GitHub Pages).
3. **Sobre, lisible, adaptée au téléphone** : une couleur par signification, pas de décor.
4. **Site public, calcul borné** : le site est accessible à tous ; personne ne doit pouvoir
   monopoliser le processeur du serveur ni y exécuter autre chose que les calculs prévus.

## 1. API (FastAPI)

Nouveau module `src/simu_mission/api.py`. Dépendances à ajouter : `fastapi`, `uvicorn`
(groupe optionnel `web` dans `pyproject.toml`).

| Point d'entrée | Rôle |
|---|---|
| `GET /api/sante` | Vérification que le service répond |
| `GET /api/configurations` | Scénario par défaut, architectures disponibles, exigences, registre des hypothèses |
| `POST /api/simuler` | Paramètres d'architecture → verdicts, métriques par tirage, courbe de convergence |
| `POST /api/animation` | Paramètres d'architecture → données d'animation sur 24 h |
| `GET /` | Sert l'interface statique |

Paramètres d'architecture acceptés : nombre de satellites, nombre de plans, phasage,
étalement en ascension droite (180 ou 360), altitude (km), inclinaison (« heliosynchrone »
ou degrés), masque d'élévation, demi-angle du champ, délai utile, nombre de tirages
(20 par défaut, 200 au maximum). Valider les entrées (Walker : t multiple de p, 0 ≤ f < p).

Refactorisation nécessaire : extraire de `charger_systeme` une fonction
`construire_systeme(parametres: dict) -> Systeme`, utilisée à la fois par le chargement YAML
et par l'API. Même chose pour remplacer le délai utile du scénario.

### Réponse de `/api/simuler`

- verdicts : identifiant, libellé, seuil, sens, estimation, bornes, marge, statut ;
- valeurs par tirage de chaque métrique ;
- **convergence** : pour chaque métrique, estimation cumulée et bornes après 1, 2, … n tirages ;
- résumé de l'architecture et empreinte de configuration.

### Réponse de `/api/animation`

Calculée sur 24 h au pas de 60 s, pour un tirage (graine du scénario) :
- traces au sol de chaque satellite (latitude, longitude par pas de temps) ;
- **rayon de l'empreinte au sol** (angle au centre de la Terre, en degrés), pris comme le plus
  petit des deux angles suivants :
  - masque d'élévation ε : λ = arccos(R·cos ε / (R + h)) − ε
  - champ de demi-angle η : λ = arcsin((R + h)/R · sin η) − η
- navires : positions ;
- accès de chaque navire : liste d'intervalles [début, fin] en minutes ;
- couverture de la zone (union des accès) et trou maximal.

## 2. Interface (page statique)

Dossier `src/simu_mission/web/` : `index.html`, `app.js`, `style.css`.
Bibliothèques : d3 (carte, graphiques) et topojson + world-atlas (côtes, échelle 110m). Elles sont
servies par le site, comme la police (`web/externe/`) : le navigateur ne contacte aucun autre serveur.
Pas de framework lourd. Code JavaScript commenté en français, comme le Python.

### Disposition de l'écran principal

- **Gauche — paramètres** : curseurs (satellites, plans, altitude, champ, délai), choix du motif
  (étoile / delta), bouton « Lancer ».
- **Centre — carte animée** (projection équirectangulaire centrée sur la zone, zoom possible
  vers le monde entier) :
  - traces au sol, position courante des satellites, empreinte (`d3.geoCircle`) ;
  - zone surveillée en pointillés ;
  - **navires colorés selon l'âge de l'information** (temps depuis la dernière observation) :
    vert vif « vu à l'instant », vert clair « moins de 2 h », gris « plus de 3 h » ;
  - curseur de temps, lecture/pause, vitesse.
- **Droite — verdicts** : une carte par exigence (valeur, seuil, marge, statut en trois
  couleurs) et l'écart avec la simulation précédente.
- **Bas — chronogramme 24 h** : barre « zone vue » (accès), trou maximal mis en évidence,
  repère de l'instant courant synchronisé avec la carte.

### Onglets secondaires

- **Monte Carlo** : courbe de convergence (estimation et intervalle en fonction du nombre de
  tirages) et histogramme des valeurs par tirage.
- **Comparaison** : tableau des architectures d'exemple (résultat de `comparer.py`).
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

- Script `scripts/exporter_vitrine.py` : calcule les réponses `simuler` et `animation` pour les
  quatre architectures d'exemple et les écrit en JSON.
- L'interface détecte l'absence d'API et passe en mode vitrine (choix limité aux architectures
  pré-calculées, curseurs remplacés par une liste).
- Déploiement par une action GitHub (`actions/deploy-pages`) depuis un dossier `site/` généré.
- Lien vers la vitrine en tête du README.

## 5. Tests

- API : `fastapi.testclient` sur chaque point d'entrée, y compris les entrées invalides.
- Rayon d'empreinte : contrôle des deux formules sur des cas calculés à la main.
- Export vitrine : les JSON produits se relisent et contiennent les quatre architectures.
- L'intégration continue existante doit rester verte.

## 6. Critères d'acceptation

| ID | Critère |
|---|---|
| IHM-01 | Depuis un téléphone, la page s'ouvre en moins de 3 s |
| IHM-02 | Passer de Walker delta 12/4/1 à étoile 12/4 met à jour les verdicts sans recharger la page |
| IHM-03 | L'animation sur 24 h tourne de façon fluide, l'instant courant est synchronisé entre carte et chronogramme |
| IHM-04 | Les résultats affichés pour une configuration d'exemple sont identiques à ceux du rapport en ligne de commande (même graine) |
| IHM-05 | Le service redémarre seul après un redémarrage du serveur |
| IHM-06 | La vitrine GitHub Pages fonctionne sans le serveur |
| IHM-07 | Seul le proxy HTTPS est joignable depuis Internet ; le port de l'API ne l'est pas |
| IHM-08 | Un même visiteur ne peut pas enchaîner les calculs au-delà de la limite fixée ; une rafale de demandes est refusée sans ralentir les autres services du serveur |
| IHM-09 | Le dépôt et le site ne contiennent aucune information personnelle ni aucun détail sur l'hébergement |
| IHM-10 | Ouvrir la page ne provoque aucune requête vers un autre site (police et bibliothèques comprises) |

## Hors périmètre de la version 0.2

Globe 3D, comptes utilisateurs, sauvegarde des études, modules détection RF / géolocalisation /
segment sol (versions suivantes, chacun ajoutera son panneau dans l'interface).

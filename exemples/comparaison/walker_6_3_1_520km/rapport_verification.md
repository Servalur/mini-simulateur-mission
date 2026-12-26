# Rapport de vérification des exigences mission

- **Scénario** : peche_illegale_zone_fictive (version 0.1)
- **Système évalué** : walker_6_3_1_520km (Walker delta 6/3/1, 520 km, i = 97,48°, masque 10°, champ ±50°)
- **Monte Carlo** : 200 tirages, pas de 30 s, fenêtre de 168 h
- **Options** : navires immobiles, imprévus non simulés
- **Graine** : 20261219 · **Empreinte de configuration** : `41ad87919ec6`
- **Généré le** : 2026-12-26 19:02 UTC

## Synthèse

0 exigence(s) conforme(s), 4 non conforme(s), 0 indéterminée(s).

## Verdicts

| Exigence | Libellé | Critère | Estimation | Intervalle | Marge | Méthode | Verdict |
|---|---|---|---|---|---|---|---|
| MIS-001 | Revisite moyenne sur la zone | ≤ 3,00 h | 3,92 | [3,92 ; 3,92] à 95 % | -0,92 | bootstrap | **NON CONFORME** |
| MIS-002 | Navire vu dans le délai utile après un instant quelconque | ≥ 0,950 | 0,765 | [0,757 ; 0,772] à 95 % | -0,193 | clopper_pearson | **NON CONFORME** |
| MIS-003 | Trou de couverture maximal (95e centile sur la zone) | ≤ 4,00 h | 4,26 | [4,26 ; 4,27] à 95 % | -0,27 | bootstrap | **NON CONFORME** |
| MIS-004 | Temps de réponse moyen | ≤ 1,75 h | 1,96 | [1,95 ; 1,96] à 95 % | -0,21 | bootstrap | **NON CONFORME** |

Règle de décision : **conforme** si la borne défavorable de l'intervalle respecte le seuil ; **non conforme** si même la borne favorable le viole ; **indéterminé** sinon (augmenter le nombre de tirages ou modifier le système). Bornes unilatérales.

Clopper-Pearson suppose des essais indépendants. Les navires d'un même tirage partagent la même géométrie de constellation : l'intervalle obtenu est donc optimiste.

## Hypothèses

| ID | Énoncé | Source | Statut |
|---|---|---|---|
| H-001 | Orbites circulaires propagées avec la seule dérive séculaire due à J2 (ni traînée, ni harmoniques supérieures) | Choix de modélisation | accepté |
| H-002 | Réception RF possible au-dessus de 10° d'élévation | Estimation, à confirmer avec l'équipe charge utile | **à confirmer** |
| H-003 | Champ de l'antenne de 50° de demi-angle autour du nadir | Simplification de la version 0.1 | **à confirmer** |
| H-010 | Par défaut, navires immobiles pendant la fenêtre simulée (l'option « navires en mouvement » permet de vérifier que l'effet sur la revisite est faible) | Simplification de la version 0.1 | accepté |
| H-011 | Navires répartis uniformément en surface dans la zone | Hypothèse par défaut, à remplacer par des densités de trafic | **à confirmer** |
| H-012 | Un délai de 3 h entre la présence du navire et sa détection reste utile à l'utilisateur | Hypothèse CONOPS | **à confirmer** |
| H-013 | Option « navires en mouvement » - trajets en ligne droite vers des destinations tirées au hasard dans la zone, entre 2 et 12 nœuds | Modèle classique de points de passage aléatoires, vitesses estimées | **à confirmer** |
| H-014 | Option « imprévus » - un navire survolé est repéré 9 fois sur 10, indépendamment d'un passage à l'autre | Valeur fictive, en attendant le module de détection RF | **à confirmer** |
| H-015 | Option « imprévus » - chaque satellite a 5 % de risque d'être en panne pendant toute la semaine simulée | Valeur fictive | **à confirmer** |
| H-016 | Coût d'une constellation = prix des satellites (croissant avec l'altitude) + un lancement par plan orbital | Montants fictifs, seulement pour comparer des architectures entre elles | **à confirmer** |

Hypothèses à confirmer avec l'utilisateur ou les équipes : H-002, H-003, H-011, H-012, H-013, H-014, H-015, H-016.

**Contrôle de traçabilité** : aucune anomalie.

## Limites du modèle

- Géométrie seule : un passage visible compte comme une détection (pas de bilan de liaison).
- Orbites circulaires, dérive J2 seule ; pas de traînée ni de maintien à poste.
- Navires immobiles, répartis uniformément au départ ; pas de densité de trafic réelle.
- Pas de segment sol : la latence de livraison n'est pas évaluée.
- Discrétisation temporelle : les accès plus courts que le pas de temps peuvent être manqués.

## Fichiers produits

- Rapport : `rapport_verification.md`
- Métriques par tirage : `tirages.csv`
- Figure : `figure_revisite.png`

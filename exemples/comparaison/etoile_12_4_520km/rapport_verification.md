# Rapport de vérification des exigences mission

- **Scénario** : peche_illegale_zone_fictive (version 0.1)
- **Système évalué** : etoile_12_4_520km (Walker étoile 12/4/1, 520 km, i = 97,48°, masque 10°, champ ±50°)
- **Monte Carlo** : 200 tirages, pas de 30 s, fenêtre de 168 h
- **Graine** : 20261219 · **Empreinte de configuration** : `e0e89771881e`
- **Généré le** : 2026-12-19 22:15 UTC

## Synthèse

4 exigence(s) conforme(s), 0 non conforme(s), 0 indéterminée(s).

## Verdicts

| Exigence | Libellé | Critère | Estimation | Intervalle | Marge | Méthode | Verdict |
|---|---|---|---|---|---|---|---|
| MIS-001 | Revisite moyenne sur la zone | ≤ 3,00 h | 1,95 | [1,95 ; 1,95] à 95 % | +1,05 | bootstrap | **CONFORME** |
| MIS-002 | Navire vu dans le délai utile après un instant quelconque | ≥ 0,950 | 0,999 | [0,998 ; 0,999] à 95 % | +0,048 | clopper_pearson | **CONFORME** |
| MIS-003 | Trou de couverture maximal (95e centile sur la zone) | ≤ 4,00 h | 3,22 | [3,22 ; 3,22] à 95 % | +0,78 | bootstrap | **CONFORME** |
| MIS-004 | Temps de réponse moyen | ≤ 1,75 h | 1,23 | [1,23 ; 1,23] à 95 % | +0,52 | bootstrap | **CONFORME** |

Règle de décision : **conforme** si la borne défavorable de l'intervalle respecte le seuil ; **non conforme** si même la borne favorable le viole ; **indéterminé** sinon (augmenter le nombre de tirages ou modifier le système). Bornes unilatérales.

Clopper-Pearson suppose des essais indépendants. Les navires d'un même tirage partagent la même géométrie de constellation : l'intervalle obtenu est donc optimiste.

## Hypothèses

| ID | Énoncé | Source | Statut |
|---|---|---|---|
| H-001 | Orbites circulaires propagées avec la seule dérive séculaire due à J2 (ni traînée, ni harmoniques supérieures) | Choix de modélisation | accepté |
| H-002 | Réception RF possible au-dessus de 10° d'élévation | Estimation, à confirmer avec l'équipe charge utile | **à confirmer** |
| H-003 | Champ de l'antenne de 50° de demi-angle autour du nadir | Simplification de la version 0.1 | **à confirmer** |
| H-010 | Navires immobiles pendant la fenêtre simulée (effet négligeable sur la revisite) | Simplification de la version 0.1 | accepté |
| H-011 | Navires répartis uniformément en surface dans la zone | Hypothèse par défaut, à remplacer par des densités de trafic | **à confirmer** |
| H-012 | Un délai de 3 h entre la présence du navire et sa détection reste utile à l'utilisateur | Hypothèse CONOPS | **à confirmer** |

Hypothèses à confirmer avec l'utilisateur ou les équipes : H-002, H-003, H-011, H-012.

**Contrôle de traçabilité** : aucune anomalie.

## Limites du modèle (version 0.1)

- Géométrie seule : un passage visible compte comme une détection (pas de bilan de liaison).
- Orbites circulaires, dérive J2 seule ; pas de traînée ni de maintien à poste.
- Navires immobiles, répartis uniformément ; pas de densité de trafic réelle.
- Pas de segment sol : la latence de livraison n'est pas évaluée.
- Discrétisation temporelle : les accès plus courts que le pas de temps peuvent être manqués.

## Fichiers produits

- Rapport : `rapport_verification.md`
- Métriques par tirage : `tirages.csv`
- Figure : `figure_revisite.png`

/* ===========================================================================
   Textes de la page : définitions et formulations en langage courant.

   Tout ce qui explique un terme technique est ici, une seule fois : les bulles « ? »,
   le vocabulaire de l'onglet Comprendre et les objectifs lisent ce même fichier.
   =========================================================================== */

"use strict";

/**
 * Vocabulaire : clé utilisée dans la page (data-terme="…") → titre et définition.
 * Règle d'écriture : une ou deux phrases, sans autre terme technique non défini.
 */
const LEXIQUE = {
  orbite: {
    titre: "Orbite (ou plan orbital)",
    texte: "Le chemin que suivent un ou plusieurs satellites autour de la Terre. Chaque orbite demande son propre lancement. Avoir plus d'orbites, c'est passer à plus d'heures différentes de la journée.",
  },
  par_orbite: {
    titre: "Satellites par orbite",
    texte: "Combien de satellites se suivent sur le même chemin, à égale distance les uns des autres. Ils passent aux mêmes heures de la journée : en ajouter rapproche les passages, sans combler les heures creuses.",
  },
  repartition: {
    titre: "Étoile ou delta",
    texte: "Deux façons classiques d'orienter les orbites les unes par rapport aux autres. On les fait pivoter autour de la Terre, sur un demi-tour (étoile) ou sur un tour complet (delta). Les satellites, eux, font toujours le tour complet de la Terre. L'onglet Comprendre montre la différence.",
  },
  etoile: {
    titre: "Walker étoile",
    texte: "D'une orbite à la suivante, on pivote autour de la Terre, sur un demi-tour en tout (180°). Vues du pôle, les orbites se croisent comme les branches d'une étoile, et chacune passe à ses propres heures.",
  },
  delta: {
    titre: "Walker delta",
    texte: "D'une orbite à la suivante, on pivote autour de la Terre, sur un tour complet (360°). Avec trois orbites inclinées, elles dessinent un triangle vu du pôle, d'où le nom de la lettre grecque delta.",
  },
  altitude: {
    titre: "Altitude",
    texte: "Plus le satellite est haut, plus il voit large. Mais il coûte plus cher : il lui faut une antenne plus sensible et une fusée plus puissante.",
  },
  empreinte: {
    titre: "Empreinte au sol",
    texte: "La partie de la Terre que le satellite voit à un instant donné : le cercle bleu sur la carte. À 520 km d'altitude, elle mesure environ 660 km de rayon.",
  },
  nadir: {
    titre: "Nadir",
    texte: "Le point du sol situé exactement sous le satellite. C'est le contraire du zénith, qui est le point du ciel juste au-dessus de vous.",
  },
  champ: {
    titre: "Champ de l'antenne",
    texte: "L'ouverture du regard du satellite. ±50° autour du nadir veut dire qu'il voit jusqu'à 50° de chaque côté du point situé sous lui.",
  },
  masque: {
    titre: "Masque d'élévation",
    texte: "Hauteur minimale du satellite au-dessus de l'horizon, vu du navire. Avec 10°, un satellite trop bas sur l'horizon ne compte pas.",
  },
  revisite: {
    titre: "Revisite",
    texte: "Le temps qui s'écoule entre deux passages au-dessus du même navire. Plus il est court, mieux on surveille.",
  },
  trou: {
    titre: "Trou de couverture",
    texte: "Une période pendant laquelle aucun satellite ne voit le navire. Le plus long trou compte beaucoup : c'est là qu'un navire peut agir sans être vu. L'objectif porte sur la durée que 95 % des navires ne dépassent pas.",
  },
  reponse: {
    titre: "Temps de réponse",
    texte: "Si l'on s'intéresse à un navire à un moment quelconque, le temps qu'il faut attendre en moyenne avant le prochain passage d'un satellite.",
  },
  delai: {
    titre: "Délai utile",
    texte: "Passé ce délai, l'information arrive trop tard pour servir. Ici, un navire doit être repéré dans les 3 heures.",
  },
  monte_carlo: {
    titre: "Monte Carlo",
    texte: "Une méthode qui répète la même simulation un grand nombre de fois en tirant au sort ce qui est incertain, puis regarde la moyenne et les écarts. Une seule simulation pourrait être un coup de chance.",
  },
  tirage: {
    titre: "Tirage",
    texte: "Une semaine simulée, avec sa date, ses navires et leurs positions tirés au sort. Deux tirages différents n'ont ni la même date ni les mêmes navires.",
  },
  incertitude: {
    titre: "Marge d'incertitude",
    texte: "La moyenne est calculée sur un nombre limité de semaines : la vraie valeur peut être un peu différente. Cette marge (ou intervalle de confiance) dit de combien. Elle ne couvre pas les erreurs dans les hypothèses.",
  },
  graine: {
    titre: "Graine",
    texte: "Le numéro de départ du tirage au sort. Avec la même graine, l'ordinateur refait exactement les mêmes tirages : on peut donc vérifier les résultats.",
  },
  notation: {
    titre: "Notation 12/4/1",
    texte: "L'écriture habituelle d'une constellation de Walker : 12 satellites au total, sur 4 orbites, avec un décalage de 1 entre orbites voisines.",
  },
  phasage: {
    titre: "Phasage",
    texte: "Le décalage entre les satellites de deux orbites voisines. Il évite qu'ils arrivent tous ensemble au même endroit.",
  },
  heliosynchrone: {
    titre: "Orbite héliosynchrone",
    texte: "Une orbite proche des pôles qui tourne au même rythme que la Terre autour du Soleil. Le satellite survole chaque lieu toujours aux mêmes heures locales.",
  },
  inclinaison: {
    titre: "Inclinaison",
    texte: "L'angle entre l'orbite et l'équateur : 0° suit l'équateur, 90° passe par les pôles.",
  },
  cout: {
    titre: "Coût fictif",
    texte: "Montant inventé, pour comparer deux constellations entre elles. Il compte le prix des satellites, qui augmente avec l'altitude, et un lancement par orbite.",
  },
  mouvement: {
    titre: "Navires en mouvement",
    texte: "Chaque navire enchaîne des trajets en ligne droite vers des destinations tirées au sort dans la zone, entre 2 et 12 nœuds (4 à 22 km/h).",
  },
  imprevus: {
    titre: "Imprévus",
    texte: "Chaque satellite a 5 % de risque d'être en panne pendant la semaine, et un passage sur dix ne repère pas le navire. Sans cette option, tout fonctionne parfaitement.",
  },
  noeud: {
    titre: "Nœud",
    texte: "L'unité de vitesse des navires : un mille marin par heure, soit 1,852 km/h.",
  },
};

/**
 * Les quatre objectifs en langage courant, par métrique du paquet Python.
 *   titre   : nom de l'objectif
 *   terme   : définition associée (clé de LEXIQUE)
 *   phrase  : la valeur mise en phrase, pour l'onglet Monte Carlo
 *   semaine : même chose pour une seule semaine (histogramme)
 */
const OBJECTIFS = {
  revisite_moyenne_h: {
    titre: "Temps moyen entre deux passages",
    court: "Entre deux passages",
    terme: "revisite",
    phrase: (valeur) => `Il s'écoule en moyenne ${valeur} entre deux passages au-dessus d'un navire`,
  },
  taux_acces_delai: {
    titre: "Navires repérés à temps",
    court: "Repérés à temps",
    terme: "delai",
    phrase: (valeur) => `${valeur} des navires sont repérés dans le délai utile`,
  },
  trou_max_p95_h: {
    titre: "Plus long trou sans surveillance",
    court: "Plus long trou",
    terme: "trou",
    phrase: (valeur) => `Le plus long trou sans surveillance dure ${valeur}`,
  },
  temps_reponse_moyen_h: {
    titre: "Attente moyenne avant d'être repéré",
    court: "Attente moyenne",
    terme: "reponse",
    phrase: (valeur) => `Il faut attendre en moyenne ${valeur} avant de repérer un navire`,
  },
};

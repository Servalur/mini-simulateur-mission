"""Protection du serveur quand le site est public.

Le simulateur fait de vrais calculs (quelques secondes à une minute de processeur par
demande). Sur un site ouvert à tous, il faut empêcher qu'un visiteur, ou un robot,
monopolise la machine. Ce module ne fait aucun calcul de mission : il décide seulement
si une demande peut être servie, et quand.

Trois mécanismes, du plus simple au plus fin :
- CacheBorne : une configuration déjà calculée est resservie sans recalcul (même
  graine = même résultat). Taille bornée pour ne pas épuiser la mémoire.
- FileDeCalcul : un seul calcul à la fois ; quelques demandes peuvent attendre leur
  tour, les suivantes sont refusées aussitôt (pas d'accumulation de demandes en attente).
- LimiteurParVisiteur : chaque visiteur (adresse IP) dispose d'une enveloppe de calcul
  sur une fenêtre glissante. Le coût d'une demande est proportionnel à son temps de
  calcul (satellites × tirages) : les réglages par défaut coûtent peu, les grosses
  études épuisent vite l'enveloppe.

Ce que ces mécanismes ne font pas : arrêter une attaque réseau massive (inondation de
paquets venue de milliers de machines). Celle-ci se traite en amont, chez l'hébergeur.
Ils garantissent en revanche que le simulateur ne consomme jamais plus d'un cœur de
processeur, quoi qu'il arrive.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque
from typing import Callable, TypeVar

Resultat = TypeVar("Resultat")


class ServeurOccupe(Exception):
    """Trop de demandes attendent déjà leur tour : la demande est refusée sans attendre."""


class LimiteDepassee(Exception):
    """Le visiteur a épuisé son enveloppe de calcul.

    Attribut
    --------
    attente_s : délai (s) au bout duquel une demande de même coût sera de nouveau acceptée
    """

    def __init__(self, attente_s: float):
        super().__init__(f"enveloppe de calcul épuisée, réessayer dans {attente_s:.0f} s")
        self.attente_s = attente_s


# ---------------------------------------------------------------------------
# Cache borné
# ---------------------------------------------------------------------------
class CacheBorne:
    """Cache « le moins récemment utilisé sort en premier », de taille fixe, utilisable
    par plusieurs fils d'exécution à la fois.

    Paramètres
    ----------
    taille_max : nombre maximal de réponses gardées en mémoire
    """

    def __init__(self, taille_max: int):
        self.taille_max = taille_max
        self._entrees: OrderedDict[str, object] = OrderedDict()
        self._verrou = threading.Lock()

    def lire(self, cle: str):
        """Réponse associée à la clé, ou None si elle n'a pas encore été calculée."""
        with self._verrou:
            if cle not in self._entrees:
                return None
            self._entrees.move_to_end(cle)        # marquée comme récemment utilisée
            return self._entrees[cle]

    def ecrire(self, cle: str, valeur: object) -> None:
        """Enregistre une réponse ; retire la plus ancienne si le cache est plein."""
        with self._verrou:
            self._entrees[cle] = valeur
            self._entrees.move_to_end(cle)
            while len(self._entrees) > self.taille_max:
                self._entrees.popitem(last=False)

    def vider(self) -> None:
        """Efface toutes les réponses (utile aux tests)."""
        with self._verrou:
            self._entrees.clear()


# ---------------------------------------------------------------------------
# File de calcul : un calcul à la fois, file d'attente courte
# ---------------------------------------------------------------------------
class FileDeCalcul:
    """Exécute les calculs un par un, avec un nombre borné de demandes en attente.

    Paramètres
    ----------
    attente_max : nombre de demandes qui peuvent attendre pendant qu'un calcul tourne
    delai_attente_s : durée maximale d'attente d'une demande avant abandon (s)
    """

    def __init__(self, attente_max: int, delai_attente_s: float):
        self.attente_max = attente_max
        self.delai_attente_s = delai_attente_s
        self._calcul = threading.Lock()          # pris pendant toute la durée d'un calcul
        self._compteur = threading.Lock()        # protège le nombre de demandes en attente
        self._en_attente = 0

    def executer(self, calcul: Callable[[], Resultat]) -> Resultat:
        """Exécute calcul() dès que la machine est libre.

        Lève ServeurOccupe si la file d'attente est pleine, ou si l'attente dépasse
        delai_attente_s.
        """
        with self._compteur:
            if self._en_attente >= self.attente_max + 1:   # +1 : celle qui calcule
                raise ServeurOccupe()
            self._en_attente += 1
        try:
            if not self._calcul.acquire(timeout=self.delai_attente_s):
                raise ServeurOccupe()
            try:
                return calcul()
            finally:
                self._calcul.release()
        finally:
            with self._compteur:
                self._en_attente -= 1


# ---------------------------------------------------------------------------
# Enveloppe de calcul par visiteur
# ---------------------------------------------------------------------------
class LimiteurParVisiteur:
    """Enveloppe de calcul par visiteur sur une fenêtre de temps glissante.

    Chaque demande a un coût (par exemple satellites × tirages). Un visiteur peut dépenser
    au plus `enveloppe` sur les `fenetre_s` dernières secondes.

    Paramètres
    ----------
    enveloppe : coût total autorisé par visiteur sur la fenêtre
    fenetre_s : durée de la fenêtre glissante (s)
    visiteurs_max : nombre de visiteurs suivis en mémoire ; au-delà, les plus anciens
        sont oubliés (borne la mémoire même face à des milliers d'adresses différentes)
    horloge : fonction qui donne l'heure en secondes (remplaçable dans les tests)
    """

    def __init__(
        self,
        enveloppe: float,
        fenetre_s: float,
        visiteurs_max: int = 10_000,
        horloge: Callable[[], float] = time.monotonic,
    ):
        self.enveloppe = enveloppe
        self.fenetre_s = fenetre_s
        self.visiteurs_max = visiteurs_max
        self.horloge = horloge
        # Pour chaque visiteur : file des (instant, coût) de ses demandes récentes
        self._historique: OrderedDict[str, deque[tuple[float, float]]] = OrderedDict()
        self._verrou = threading.Lock()

    def consommer(self, visiteur: str, cout: float) -> None:
        """Débite le coût d'une demande de l'enveloppe du visiteur.

        Lève LimiteDepassee si l'enveloppe ne suffit pas ; rien n'est débité dans ce cas.
        """
        if cout > self.enveloppe:
            raise LimiteDepassee(self.fenetre_s)   # demande plus chère que toute l'enveloppe
        maintenant = self.horloge()
        with self._verrou:
            demandes = self._historique.setdefault(visiteur, deque())
            self._historique.move_to_end(visiteur)

            # Oubli des demandes sorties de la fenêtre glissante
            while demandes and demandes[0][0] <= maintenant - self.fenetre_s:
                demandes.popleft()

            depense = sum(c for _, c in demandes)
            if depense + cout > self.enveloppe:
                # Attente : jusqu'à ce que suffisamment de demandes anciennes sortent de la fenêtre
                a_liberer = depense + cout - self.enveloppe
                for instant, c in demandes:
                    a_liberer -= c
                    if a_liberer <= 0:
                        raise LimiteDepassee(max(0.0, instant + self.fenetre_s - maintenant))
                raise LimiteDepassee(self.fenetre_s)

            demandes.append((maintenant, cout))

            # Mémoire bornée : on oublie les visiteurs les moins récents
            while len(self._historique) > self.visiteurs_max:
                self._historique.popitem(last=False)

    def vider(self) -> None:
        """Oublie tous les visiteurs (utile aux tests)."""
        with self._verrou:
            self._historique.clear()

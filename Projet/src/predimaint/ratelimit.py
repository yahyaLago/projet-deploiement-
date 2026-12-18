"""Limitation de debit par utilisateur (fenetre fixe, en memoire).

Chaque cle API identifie un utilisateur (nom + role). Le limiteur compte les
requetes autorisees dans une fenetre glissante de 60 secondes, **par
utilisateur** : saturer sa cle ne bloque pas les autres.

Ce choix est volontairement simple : pas de dependance externe, aucune donnee
persistee. Consequences assumees :
- les compteurs sont remis a zero au redemarrage de l'API ;
- avec plusieurs workers uvicorn, chaque worker a son propre compteur (pour un
  service multi-workers, il faudrait Redis ou un reverse proxy).
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable


class LimiteAtteinte(RuntimeError):
    """Levee quand un utilisateur depasse son quota de requetes."""

    def __init__(self, utilisateur: str, limite: int, retry_after: int) -> None:
        self.utilisateur = utilisateur
        self.limite = limite
        self.retry_after = retry_after
        super().__init__(
            f"Limite de {limite} requetes par minute atteinte pour {utilisateur}."
        )


class RateLimiter:
    """Compteur en memoire : une fenetre fixe par utilisateur."""

    def __init__(self, horloge: Callable[[], float] = time.monotonic) -> None:
        self._horloge = horloge
        self._fenetres: dict[str, tuple[float, int]] = {}
        self._verrou = threading.Lock()

    def verifier(self, utilisateur: str, limite: int, fenetre_s: float = 60.0) -> None:
        """Consomme une requete pour `utilisateur` ou leve `LimiteAtteinte`.

        `limite <= 0` desactive la limitation (utile pour les tests de charge).
        """
        if limite <= 0:
            return
        maintenant = self._horloge()
        with self._verrou:
            debut, compteur = self._fenetres.get(utilisateur, (maintenant, 0))
            if maintenant - debut >= fenetre_s:
                debut, compteur = maintenant, 0
            compteur += 1
            self._fenetres[utilisateur] = (debut, compteur)
            if compteur > limite:
                reste = max(0.0, fenetre_s - (maintenant - debut))
                raise LimiteAtteinte(
                    utilisateur, limite, max(1, math.ceil(reste))
                )

    def reset(self) -> None:
        """Efface tous les compteurs (tests, redemarrage simule)."""
        with self._verrou:
            self._fenetres.clear()


# Instance partagee par l'API. Les tests la remettent a zero entre deux cas.
limiteur = RateLimiter()

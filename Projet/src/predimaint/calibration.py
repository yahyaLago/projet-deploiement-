"""Calibration des probabilites du modele (Platt / isotone).

Une foret aleatoire classe bien mais ses probabilites brutes sont concentrees
pres de 0 et 1 : afficher 0,13 quand la frequence reelle est 0,04 induit
l'utilisateur en erreur. La calibration apprend une fonction monotone qui
transforme la probabilite brute en probabilite mieux calee, **sans changer
l'ordre des predictions**.

Deux methodes, apprises uniquement sur les probabilites hors pli du jeu
d'entrainement (jamais sur le jeu de test) :
- `platt` : regression logistique sur le logit de la probabilite brute (lisse,
  garde le rappel du seuil oriente) ;
- `isotonic` : regression isotone, plus souple mais qui peut aplatir les
  extremes et decaler le seuil ;
- `none` : probabilites brutes, pour comparer.

Regle : si un ancien bundle n'a pas de calibrateur, `Predictor` retombe sur
`none` et rien ne casse.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

METHODES = ("platt", "isotonic", "none")


def logit(probabilites: Any) -> np.ndarray:
    """Logit d'une probabilite, borne pour eviter log(0)."""
    p = np.clip(np.asarray(probabilites, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def ajuster_calibrateur(
    probabilites: Any, cible: Any, methode: str = "platt"
) -> Any:
    """Ajuste le calibrateur sur des probabilites hors pli et la cible reelle."""
    if methode not in METHODES:
        raise ValueError(
            f"Calibration inconnue : {methode!r} (attendu : {', '.join(METHODES)})."
        )
    p = np.asarray(probabilites, dtype=float)
    y = np.asarray(cible)
    if methode == "none":
        return None
    if methode == "platt":
        modele = LogisticRegression(max_iter=1_000, random_state=42)
        return modele.fit(logit(p).reshape(-1, 1), y)
    return IsotonicRegression(out_of_bounds="clip").fit(p, y)


def appliquer_calibrateur(
    calibrateur: Any, probabilites: Any, methode: str = "platt"
) -> np.ndarray:
    """Applique le calibrateur ; sans calibrateur, renvoie les probabilites brutes."""
    p = np.atleast_1d(np.asarray(probabilites, dtype=float))
    if methode in (None, "none") or calibrateur is None:
        return p
    if methode == "platt":
        return calibrateur.predict_proba(logit(p).reshape(-1, 1))[:, 1]
    return np.asarray(calibrateur.predict(p), dtype=float)

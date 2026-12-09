"""Explication locale, volontairement simple et honnete.

On ne fait pas de SHAP dans cette phase : ce serait une dependance lourde
pour un premier jet. On combine deux informations deja disponibles :
- l'importance globale de la variable dans la foret ;
- l'ecart standardise de la valeur courante par rapport a l'entrainement.

Le resultat repond a la question « qu'est-ce qui, dans CE releve, sort le plus
de l'ordinaire sur une variable qui compte ? ». C'est une heuristique, pas une
attribution exacte : le document de conception le precise.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def top_factors(bundle: dict[str, Any], ligne: pd.DataFrame, k: int = 3) -> list[dict]:
    """Renvoie les k variables les plus contributives, contributions normalisees."""
    importances: dict[str, float] = bundle.get("importances", {})
    reference = bundle.get("reference", {})
    moyennes = reference.get("mean", {})
    ecarts = reference.get("std", {})

    valeurs = ligne.iloc[0]
    scores: list[tuple[str, float, float]] = []

    for feature in bundle.get("features", []):
        valeur = float(valeurs[feature])
        moyenne = float(moyennes.get(feature, 0.0))
        ecart = float(ecarts.get(feature, 0.0))
        z = abs(valeur - moyenne) / ecart if ecart > 1e-9 else 0.0
        score = float(importances.get(feature, 0.0)) * z
        scores.append((feature, valeur, score))

    total = sum(s for _, _, s in scores)
    facteurs = [
        {
            "feature": nom,
            "value": round(valeur, 3),
            "contribution": round(score / total, 3) if total > 0 else 0.0,
        }
        for nom, valeur, score in scores
        if score > 0
    ]
    facteurs.sort(key=lambda item: item["contribution"], reverse=True)
    return facteurs[:k]

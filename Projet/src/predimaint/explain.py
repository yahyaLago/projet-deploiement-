"""Explications du modele : importance globale et effet local des variables (TP10).

Deux niveaux :
- `importance_globale` : quelles variables comptent pour le modele (impurete de
  la foret, ou coefficients pour un modele lineaire) ;
- `contributions_locales` : pour un releve precis, de combien la probabilite
  baisse si on remet chaque variable a sa valeur moyenne d'entrainement.

Le modele de production est une foret aleatoire : il n'existe pas de
decomposition additive exacte comme SHAP sur une regression logistique. Les
contributions locales sont donc des variations de probabilite (methode par
occlusion), et `residual` mesure ce que la somme des contributions n'explique
pas (interactions entre variables, calibration). On l'annonce plutot que de
presenter une somme fausse comme exacte.

`top_factors` (heuristique historique de `/predict`) reste disponible pour
l'interface : importance x ecart standardise.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pandas as pd


def importance_globale(model: Any, features: list[str]) -> dict[str, float]:
    """Importance globale des variables, dans l'ordre de `features`.

    - foret : `feature_importances_` (impurete, somme a 1) ;
    - modele lineaire dans un Pipeline : coefficients `coef_` (signe conserve).
    """
    if hasattr(model, "feature_importances_"):
        valeurs = model.feature_importances_
    elif hasattr(model, "named_steps"):
        clf = model.named_steps.get("clf", list(model.named_steps.values())[-1])
        if not hasattr(clf, "coef_"):
            raise TypeError("Modele sans importance globale exploitable.")
        valeurs = clf.coef_[0]
    elif hasattr(model, "coef_"):
        valeurs = model.coef_[0]
    else:
        raise TypeError("Modele sans importance globale exploitable.")
    return {
        feature: round(float(valeur), 4)
        for feature, valeur in zip(features, valeurs, strict=True)
    }


def contributions_locales(
    probabilite_fn: Callable[[pd.DataFrame], Any],
    features: list[str],
    ligne: pd.DataFrame,
    reference: dict[str, float],
) -> dict[str, Any]:
    """Effet local de chaque variable par rapport au releve moyen d'entrainement.

    Pour chaque variable, on remet sa valeur a la moyenne de reference dans le
    releve et on mesure la baisse de probabilite : `p(releve) - p(releve modifie)`.
    Une contribution positive signifie que la valeur observee pousse le risque a
    la hausse. Tri par valeur absolue decroissante.

    Ce n'est pas une decomposition additive exacte pour une foret :
    `base_probability + somme(contributions) + residual = failure_probability`.
    """
    valeurs = ligne.iloc[0]
    base_ligne = pd.DataFrame(
        [{f: float(reference.get(f, valeurs[f])) for f in features}]
    )[features]
    base = float(probabilite_fn(base_ligne)[0])
    proba = float(probabilite_fn(ligne[features])[0])
    detail = []
    for feature in features:
        remplace = ligne[features].copy()
        remplace[feature] = float(reference.get(feature, valeurs[feature]))
        p = float(probabilite_fn(remplace)[0])
        detail.append(
            {
                "feature": feature,
                "value": round(float(valeurs[feature]), 3),
                "contribution": round(proba - p, 4),
            }
        )
    detail.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    somme = base + sum(item["contribution"] for item in detail)
    return {
        "method": "effet_de_retrait_valeur_moyenne",
        "base_probability": round(base, 4),
        "failure_probability": round(proba, 4),
        "additive": abs(proba - somme) < 1e-3,
        "residual": round(proba - somme, 4),
        "contributions": detail,
    }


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

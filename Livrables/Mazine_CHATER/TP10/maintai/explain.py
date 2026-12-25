"""TP10 : expliquer ce qui compte, et pourquoi telle alerte.

Pour une regression logistique sur des variables standardisees, le logit est
une somme exacte :
    base + somme(coefficient x valeur standardisee) = logit = ln(p / (1 - p)).

- `importance_globale` renvoie les coefficients du modele dans l'ordre de
  FEATURES (un dictionnaire feature -> coefficient arrondi a 3 chiffres).
- `contributions` donne la decomposition locale d'un releve, triee par
  contribution absolue decroissante.

Ces explications decrivent le modele, pas la cause physique d'une panne.

Usage : python -m maintai.explain
"""
from __future__ import annotations

import json
import math

import joblib
import pandas as pd

from maintai.config import FEATURES, get_settings


def importance_globale(model) -> dict[str, float]:
    """Coefficient de chaque variable, dans l'ordre du contrat d'entree FEATURES."""
    coefficients = model.named_steps["clf"].coef_[0]
    return {
        feature: round(float(coef), 3)
        for feature, coef in zip(FEATURES, coefficients, strict=True)
    }


def contributions(model, releve: dict) -> dict:
    """Decomposition exacte du logit pour un releve (regression logistique).

    Le releve est remis dans l'ordre FEATURES avant standardisation, pour que
    l'ordre des champs du JSON n'ait aucune importance. Une contribution vaut
    coefficient x valeur standardisee ; la base est l'intercept du modele.
    """
    ligne = pd.DataFrame([releve])[FEATURES]
    standardisee = model.named_steps["scale"].transform(ligne)[0]
    coefficients = model.named_steps["clf"].coef_[0]
    base = float(model.named_steps["clf"].intercept_[0])

    detail = []
    for feature, coef, valeur_std in zip(FEATURES, coefficients, standardisee, strict=True):
        contribution = float(coef) * float(valeur_std)
        detail.append(
            {
                "feature": feature,
                "valeur": round(float(releve[feature]), 3),
                "standardisee": round(float(valeur_std), 3),
                "contribution": round(contribution, 3),
            }
        )
    detail.sort(key=lambda item: abs(item["contribution"]), reverse=True)

    logit = base + sum(float(c) * float(v) for c, v in zip(coefficients, standardisee, strict=True))
    probabilite = 1.0 / (1.0 + math.exp(-logit))
    return {
        "base": round(base, 3),
        "contributions": detail,
        "logit": round(logit, 3),
        "failure_probability": round(probabilite, 4),
    }


def main() -> None:
    """Affiche l'importance globale et explique un relevé d'exemple."""
    settings = get_settings()
    if not settings.model_path.exists():
        raise SystemExit(
            "Modele introuvable : lancez python -m maintai.dataset puis python -m maintai.train."
        )
    model = joblib.load(settings.model_path)
    print("Importance globale (coefficients standardises, |valeur| decroissante) :")
    for feature, coefficient in sorted(
        importance_globale(model).items(), key=lambda item: abs(item[1]), reverse=True
    ):
        print(f"  {feature:<18} {coefficient:+.3f}")

    releve = {
        "temperature_c": 72.5,
        "vibration_mm_s": 6.1,
        "load_pct": 85.0,
        "runtime_hours": 15_000,
    }
    resultat = contributions(model, releve)
    print(f"\nExplication du releve {releve} :")
    print(f"  base = {resultat['base']:+.3f}")
    for item in resultat["contributions"]:
        print(f"  {item['feature']:<18} {item['contribution']:+.3f} (valeur {item['valeur']})")
    print(f"  logit = {resultat['logit']:+.3f} -> probabilite = {resultat['failure_probability']:.4f}")
    print(json.dumps(resultat, ensure_ascii=False))


if __name__ == "__main__":
    main()

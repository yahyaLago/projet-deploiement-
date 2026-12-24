"""TP10 · sprint 2 : expliquer une alerte.

Le modèle est une régression logistique sur des variables standardisées, donc pour un relevé :
    logit = base + Σ coef_i × z_i      et      probabilité = 1 / (1 + e^-logit)
Chaque terme coef_i × z_i est la contribution exacte de la variable i : pas d'approximation.

Usage : python -m maintai.explain
"""
import json
import math

import joblib
import numpy as np
import pandas as pd

from maintai.config import FEATURES, get_settings

EXEMPLE = {"temperature_c": 72.5, "vibration_mm_s": 6.1, "load_pct": 85.0, "runtime_hours": 15_000}


def importance_globale(model) -> list[tuple[str, float]]:
    """Le coefficient standardisé de chaque variable, dans l'ordre de FEATURES."""
    return [(f, round(float(c), 3)) for f, c in zip(FEATURES, model.named_steps["clf"].coef_[0], strict=True)]


def contributions(model, reading: dict) -> dict:
    """base + somme des contributions = logit ; contributions triées par |valeur| décroissante."""
    z = model.named_steps["scale"].transform(pd.DataFrame([reading])[FEATURES])[0]   # même ordre qu'à l'entraînement
    coef = model.named_steps["clf"].coef_[0]
    base = float(model.named_steps["clf"].intercept_[0])
    termes = coef * z
    logit = base + float(np.sum(termes))
    detail = [{"feature": f, "valeur": round(float(reading[f]), 3), "standardisee": round(float(zi), 3),
               "contribution": round(float(t), 3)} for f, zi, t in zip(FEATURES, z, termes, strict=True)]
    detail.sort(key=lambda d: abs(d["contribution"]), reverse=True)
    return {"base": round(base, 3), "contributions": detail, "logit": round(logit, 3),
            "failure_probability": round(1 / (1 + math.exp(-logit)), 4)}


def main() -> None:
    s = get_settings()
    if not s.model_path.exists():
        raise SystemExit("Pas de modèle : lancez python -m maintai.dataset puis python -m maintai.train")
    model = joblib.load(s.model_path)
    print("Importance globale (coefficients standardisés) :")
    for f, c in sorted(importance_globale(model), key=lambda x: abs(x[1]), reverse=True):
        print(f"  {f:<16} {c:+.3f}")
    r = contributions(model, EXEMPLE)
    print(f"\nRelevé {EXEMPLE}\n  base             {r['base']:+.3f}")
    for d in r["contributions"]:
        print(f"  {d['feature']:<16} {d['contribution']:+.3f}   (valeur {d['valeur']}, standardisée {d['standardisee']:+.3f})")
    print(f"  logit            {r['logit']:+.3f}  ->  probabilité {r['failure_probability']}")
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()

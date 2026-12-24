"""Evaluation par le cout des erreurs (TP10).

Une panne ratee (faux negatif, FN) et une fausse alerte (faux positif, FP)
n'ont pas le meme prix pour l'atelier. Par defaut :
- panne ratee : 10 000 DH ;
- fausse alerte : 1 500 DH.

Le seuil theorique (si les probabilites sont calibrees) vaut
`cout_fausse_alerte / (cout_fausse_alerte + cout_panne) = 0,130`.
Le seuil reellement retenu pour PrediMaint reste choisi sur validation (0,27) :
l'ADR 009 explique pourquoi le seuil purement "cout" (0,37 sur validation)
ferait tomber le rappel sous le critere de 0,85.

Usage : python -m predimaint.evaluation
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from .calibration import appliquer_calibrateur
from .config import get_settings
from .data import load_ai4i, make_synthetic
from .features import FEATURES, add_features
from .predict import Predictor
from .train import compute_metrics

COUT_PANNE = 10_000.0
COUT_FAUSSE_ALERTE = 1_500.0
SEUILS_COUT = [round(0.05 * i, 2) for i in range(1, 20)]


def cout_erreurs(
    fn: float,
    fp: float,
    cout_panne: float = COUT_PANNE,
    cout_fausse_alerte: float = COUT_FAUSSE_ALERTE,
) -> float:
    """Cout total : FN x cout panne + FP x cout fausse alerte."""
    return float(fn) * cout_panne + float(fp) * cout_fausse_alerte


def seuil_theorique(
    cout_panne: float = COUT_PANNE,
    cout_fausse_alerte: float = COUT_FAUSSE_ALERTE,
) -> float:
    """p x cout_panne > (1 - p) x cout_alerte => p > alerte / (alerte + panne)."""
    return round(cout_fausse_alerte / (cout_fausse_alerte + cout_panne), 3)


def matrice_confusion(y_true: Any, probabilites: Any, seuil: float) -> dict[str, int]:
    """Compte VP, FP, FN, VN ; une alerte est emise quand p >= seuil."""
    tp = fp = fn = tn = 0
    for vrai, p in zip(y_true, probabilites, strict=True):
        alerte = p >= seuil
        if alerte and vrai:
            tp += 1
        elif alerte and not vrai:
            fp += 1
        elif not alerte and vrai:
            fn += 1
        else:
            tn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn}


def metriques_cout(
    y_true: Any,
    probabilites: Any,
    seuil: float,
    cout_panne: float = COUT_PANNE,
    cout_fausse_alerte: float = COUT_FAUSSE_ALERTE,
) -> dict[str, float]:
    """Metriques du seuil + cout total des erreurs."""
    m = compute_metrics(
        np.asarray(y_true), np.asarray(probabilites, dtype=float), seuil
    )
    return {
        "seuil": seuil,
        "rappel": m["recall"],
        "precision": m["precision"],
        "f2": m["f2"],
        "fn": m["fn"],
        "fp": m["fp"],
        "cout": round(cout_erreurs(m["fn"], m["fp"], cout_panne, cout_fausse_alerte), 2),
    }


def tableau_couts(
    y_true: Any,
    probabilites: Any,
    seuils: list[float] | None = None,
    cout_panne: float = COUT_PANNE,
    cout_fausse_alerte: float = COUT_FAUSSE_ALERTE,
) -> list[dict[str, float]]:
    """Une ligne par seuil : rappel, F2, FP, FN et cout total."""
    seuils = seuils if seuils is not None else SEUILS_COUT
    return [
        metriques_cout(y_true, probabilites, float(seuil), cout_panne, cout_fausse_alerte)
        for seuil in seuils
    ]


def meilleur_seuil_par_cout(
    y_true: Any,
    probabilites: Any,
    seuils: list[float] | None = None,
    cout_panne: float = COUT_PANNE,
    cout_fausse_alerte: float = COUT_FAUSSE_ALERTE,
) -> dict[str, float]:
    """Ligne du seuil le moins cher ; a cout egal, garde le seuil le plus haut."""
    lignes = tableau_couts(
        y_true, probabilites, seuils, cout_panne, cout_fausse_alerte
    )
    return min(lignes, key=lambda ligne: (ligne["cout"], -ligne["seuil"]))


def _probabilites_test(df: Any, bundle: dict[str, Any]) -> tuple[Any, np.ndarray]:
    """Probabilites calibrees sur le jeu de test, avec le meme decoupage que train."""
    from sklearn.model_selection import train_test_split

    enrichi = add_features(df) if "temp_diff_k" not in df.columns else df
    X, y = enrichi[FEATURES], enrichi["machine_failure"]
    _, X_test, _, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42
    )
    brute = bundle["model"].predict_proba(X_test)[:, 1]
    proba = appliquer_calibrateur(
        bundle.get("calibrator"), brute, bundle.get("calibration_method", "none")
    )
    return y_test, proba


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tableau des couts par seuil (TP10).")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--data", type=Path, help="CSV AI4I 2020")
    source.add_argument("--synthetic", action="store_true")
    parser.add_argument("--n-synthetic", type=int, default=4_000)
    parser.add_argument("--model", type=Path, default=None)
    parser.add_argument("--cout-panne", type=float, default=COUT_PANNE)
    parser.add_argument("--cout-alerte", type=float, default=COUT_FAUSSE_ALERTE)
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    settings = get_settings()
    if args.data:
        df = load_ai4i(args.data)
        source = str(args.data)
    elif settings.data_path.exists():
        df = load_ai4i(settings.data_path)
        source = str(settings.data_path)
    else:
        df = make_synthetic(n=args.n_synthetic)
        source = f"synthetique (n={args.n_synthetic})"
    model_path = args.model or settings.model_path
    if not Path(model_path).exists():
        raise SystemExit(f"Modele introuvable : {model_path}")
    bundle = Predictor.load(model_path).bundle
    y_test, proba = _probabilites_test(df, bundle)

    print(f"source : {source} ({len(y_test)} lignes de test)")
    print("seuil  rappel  precision  f2     FN   FP   cout (DH)")
    for ligne in tableau_couts(y_test, proba, None, args.cout_panne, args.cout_alerte):
        print(
            f"{ligne['seuil']:.2f}   {ligne['rappel']:.3f}   {ligne['precision']:.3f}      "
            f"{ligne['f2']:.3f}  {int(ligne['fn']):>3}  {int(ligne['fp']):>3}  "
            f"{ligne['cout']:>10.0f}"
        )
    meilleur = meilleur_seuil_par_cout(
        y_test, proba, None, args.cout_panne, args.cout_alerte
    )
    actuel = metriques_cout(
        y_test, proba, bundle["threshold"], args.cout_panne, args.cout_alerte
    )
    print(
        json.dumps(
            {
                "seuil_du_modele": bundle["threshold"],
                "cout_du_modele": actuel["cout"],
                "seuil_theorique": seuil_theorique(args.cout_panne, args.cout_alerte),
                "seuil_le_moins_cher": meilleur["seuil"],
                "cout_le_moins_cher": meilleur["cout"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

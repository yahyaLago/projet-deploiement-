"""Entrainement, evaluation et enregistrement du modele.

Le script fait trois choses, dans cet ordre :
1. il calcule les deux baselines imposees par le cahier des charges ;
2. il entraine une foret aleatoire et choisit son seuil par validation
   croisee (le seuil ne doit pas etre choisi sur le jeu de test) ;
3. il mesure le tout sur les 20 % de test isoles, puis sauvegarde un bundle
   unique et journalise le run dans MLflow.

Usage :
    python -m predimaint.train --data data/raw/ai4i2020.csv
    python -m predimaint.train --synthetic          # sans fichier de donnees
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    fbeta_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .calibration import METHODES as CALIBRATION_METHODES
from .calibration import ajuster_calibrateur, appliquer_calibrateur
from .config import RACINE, VERSION
from .data import empreinte_donnees, load_ai4i, make_synthetic, split_xy
from .features import FEATURES, FEATURES_BRUTES

# ---------------------------------------------------------------------------
# Metriques
# ---------------------------------------------------------------------------


def compute_metrics(y_true: Any, probabilites: np.ndarray, seuil: float) -> dict[str, float]:
    """Calcule les metriques a un seuil donne.

    F2 est la metrique principale : le rappel y compte double, ce qui
    correspond au cout asymetrique des erreurs (voir l'etude de conception).
    """
    predictions = (probabilites >= seuil).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true, predictions, labels=[0, 1]).ravel()
    faux_alertes = fp / (fp + tn) if (fp + tn) else 0.0

    return {
        "accuracy": round(float(accuracy_score(y_true, predictions)), 4),
        "precision": round(float(precision_score(y_true, predictions, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, predictions, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, predictions, zero_division=0)), 4),
        "f2": round(float(fbeta_score(y_true, predictions, beta=2, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y_true, probabilites)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, probabilites)), 4),
        # Score de Brier : erreur quadratique moyenne de la probabilite predite.
        # Sert de diagnostic de calibration (le modele n'est pas calibre).
        "brier": round(float(brier_score_loss(y_true, probabilites)), 5),
        "false_alarm_rate": round(float(faux_alertes), 4),
        "tp": float(tp),
        "fp": float(fp),
        "fn": float(fn),
        "tn": float(tn),
    }


def best_threshold(y_true: Any, probabilites: np.ndarray, tolerance: float = 0.01) -> float:
    """Seuil de decision choisi sur les probabilites de validation croisee.

    On prend le seuil qui maximise F2, puis — si plusieurs seuils sont a moins
    de `tolerance` du maximum — le plus bas d'entre eux. Justification : a
    performance quasi identique, on prefere le rappel le plus eleve, parce
    qu'un faux negatif coute plus cher qu'un faux positif. La tolerance evite
    de choisir un seuil sur un maximum de courbe instable.
    """
    seuils = np.arange(0.05, 0.96, 0.01)
    scores = np.array(
        [
            fbeta_score(y_true, (probabilites >= seuil).astype(int), beta=2, zero_division=0)
            for seuil in seuils
        ]
    )

    retenus = scores >= scores.max() - tolerance
    return round(float(seuils[int(np.argmax(retenus))]), 2)


def _probabilites_croisees(modele: Any, X: Any, y: Any) -> np.ndarray:
    """Probabilites hors pli : chaque ligne est predite par un modele qui ne l'a pas vue."""
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    return cross_val_predict(modele, X, y, cv=cv, method="predict_proba")[:, 1]


# ---------------------------------------------------------------------------
# Entrainement
# ---------------------------------------------------------------------------


def train_model(
    df: Any = None,
    *,
    model_dir: str | Path = RACINE / "models",
    n_estimators: int = 300,
    test_size: float = 0.2,
    seed: int = 42,
    log_mlflow: bool = False,
    calibration: str = "platt",
) -> dict[str, Any]:
    """Entraine le modele et ecrit `model.joblib`. Renvoie le rapport complet.

    `calibration` vaut `platt` par defaut, `isotonic` ou `none`. Le calibrateur
    est ajuste sur les probabilites hors pli de l'entrainement ; le seuil est
    ensuite choisi sur les probabilites calibrees.
    """
    if df is None:
        raise ValueError("Fournissez un DataFrame (load_ai4i ou make_synthetic).")

    # Empreinte du tableau exact utilise (TP5) : elle part dans le bundle et
    # dans MLflow, ce qui permet de relier un modele a ses donnees.
    empreinte = empreinte_donnees(df)

    X, y = split_xy(df)
    if y.nunique() < 2:
        raise ValueError("La cible ne contient qu'une classe : impossible d'entrainer.")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, stratify=y, random_state=seed
    )

    # --- Baseline 1 : classifieur majoritaire -----------------------------
    naif = DummyClassifier(strategy="most_frequent").fit(X_train, y_train)
    proba_naif = naif.predict_proba(X_test)[:, 1]

    # --- Baseline 2 : regression logistique sur capteurs bruts ------------
    # Volontairement sans variables derivees : c'est la baseline « simple »
    # du cahier des charges, celle que l'ingenierie de variables doit battre.
    logistique = Pipeline(
        [
            ("standardisation", StandardScaler()),
            (
                "modele",
                LogisticRegression(max_iter=2_000, class_weight="balanced", random_state=seed),
            ),
        ]
    )
    proba_log_cv = _probabilites_croisees(logistique, X_train[FEATURES_BRUTES], y_train)
    seuil_log = best_threshold(y_train, proba_log_cv)
    logistique.fit(X_train[FEATURES_BRUTES], y_train)
    proba_log = logistique.predict_proba(X_test[FEATURES_BRUTES])[:, 1]

    # --- Modele candidat : foret aleatoire --------------------------------
    foret = RandomForestClassifier(
        n_estimators=n_estimators,
        min_samples_leaf=2,
        max_features="sqrt",
        class_weight="balanced_subsample",
        random_state=seed,
        n_jobs=-1,
    )
    proba_foret_cv_brute = _probabilites_croisees(foret, X_train, y_train)
    # Calibration apprise uniquement sur les plis d'entrainement (TP : jamais
    # sur le jeu de test). Le seuil est choisi sur les probabilites calibrees.
    calibrateur = ajuster_calibrateur(proba_foret_cv_brute, y_train, calibration)
    proba_foret_cv = appliquer_calibrateur(calibrateur, proba_foret_cv_brute, calibration)
    seuil_foret = best_threshold(y_train, proba_foret_cv)
    foret.fit(X_train, y_train)
    proba_foret_brute = foret.predict_proba(X_test)[:, 1]
    proba_foret = appliquer_calibrateur(calibrateur, proba_foret_brute, calibration)

    # --- Evaluation sur le jeu de test isole ------------------------------
    metriques_naif = compute_metrics(y_test, proba_naif, 0.5)
    metriques_log = compute_metrics(y_test, proba_log, seuil_log)
    metriques_foret = compute_metrics(y_test, proba_foret, seuil_foret)

    importances = {
        nom: round(float(valeur), 4)
        for nom, valeur in zip(FEATURES, foret.feature_importances_, strict=True)
    }

    bundle = {
        "model": foret,
        "threshold": seuil_foret,
        "features": FEATURES,
        "metrics": metriques_foret,
        "importances": importances,
        "reference": {
            "mean": {c: round(float(v), 6) for c, v in X_train.mean().items()},
            "std": {c: round(float(v), 6) for c, v in X_train.std().items()},
        },
        "version": VERSION,
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "data_sha256": empreinte,
        "calibration_method": calibration,
        "calibrator": calibrateur,
        "baselines": {
            "naive": metriques_naif,
            "logistique": metriques_log,
            "seuil_logistique": seuil_log,
        },
    }

    model_dir = Path(model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    chemin_modele = model_dir / "model.joblib"
    joblib.dump(bundle, chemin_modele)

    rapport = {
        "model_path": str(chemin_modele),
        "threshold": seuil_foret,
        "metrics": metriques_foret,
        "baselines": bundle["baselines"],
        "importances": importances,
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "n_features": len(FEATURES),
        "prevalence_train": round(float(y_train.mean()), 4),
        "data_sha256": empreinte,
        "calibration_method": calibration,
    }

    if log_mlflow:
        _log_mlflow(bundle, rapport, X_train)

    return rapport


def _log_mlflow(bundle: dict[str, Any], rapport: dict[str, Any], X_train: Any) -> None:
    """Journalise params, metriques et modele dans MLflow (local par defaut).

    L'URI de suivi peut etre changee avec `PREDIMAINT_MLFLOW_URI` (utile pour
    un test isole dans un dossier temporaire) ; par defaut, base SQLite locale
    `mlflow.db` a la racine du projet.
    """
    import mlflow
    import mlflow.sklearn
    from mlflow.models import infer_signature

    tracking = os.getenv(
        "PREDIMAINT_MLFLOW_URI",
        f"sqlite:///{(RACINE / 'mlflow.db').as_posix()}",
    )
    mlflow.set_tracking_uri(tracking)
    mlflow.set_experiment("predimaint")

    modele = bundle["model"]
    signature = infer_signature(X_train, modele.predict(X_train))

    with mlflow.start_run(run_name=f"rf-{VERSION}"):
        mlflow.log_params(
            {
                "modele": "RandomForestClassifier",
                "n_estimators": modele.n_estimators,
                "min_samples_leaf": modele.min_samples_leaf,
                "max_features": modele.max_features,
                "class_weight": modele.class_weight,
                "seuil": bundle["threshold"],
                "version": VERSION,
                "data_sha256": bundle.get("data_sha256", "inconnue"),
                "calibration": bundle.get("calibration_method", "none"),
            }
        )
        mlflow.log_metrics({f"test_{cle}": val for cle, val in bundle["metrics"].items()})
        mlflow.log_metrics(
            {
                f"baseline_logistique_{cle}": val
                for cle, val in rapport["baselines"]["logistique"].items()
            }
        )
        mlflow.sklearn.log_model(
            modele,
            name="model",
            signature=signature,
            input_example=X_train.head(3),
            # Le modele est entraine dans ce processus : ses arbres sont surs.
            skops_trusted_types=["sklearn.tree._tree.Tree"],
        )


# ---------------------------------------------------------------------------
# Affichage et ligne de commande
# ---------------------------------------------------------------------------


def _afficher(rapport: dict[str, Any]) -> None:
    """Rapport lisible dans un terminal, sans dependance externe."""
    foret = rapport["metrics"]
    log = rapport["baselines"]["logistique"]
    naif = rapport["baselines"]["naive"]

    print("\n=== Entrainement termine ===")
    print(f"  exemple : {rapport['n_train']} lignes d'entrainement, "
          f"{rapport['n_test']} de test, {rapport['n_features']} variables")
    print(f"  prevalence des pannes (train) : {rapport['prevalence_train']:.2%}")
    print(f"  seuil de decision : {rapport['threshold']:.2f}")
    print(f"  modele : {rapport['model_path']}")

    print("\n  modele                 rappel    F2     precision  PR-AUC   fausses alertes")
    for nom, metriques in (
        ("B1 majoritaire", naif),
        (f"B2 logistique (s={rapport['baselines']['seuil_logistique']:.2f})", log),
        (f"Foret (s={rapport['threshold']:.2f})", foret),
    ):
        print(
            f"  {nom:<22} {metriques['recall']:.3f}    {metriques['f2']:.3f}  "
            f"{metriques['precision']:.3f}      {metriques['pr_auc']:.3f}    "
            f"{metriques['false_alarm_rate']:.3f}"
        )

    gain = foret["f2"] - log["f2"]
    print("\n  criteres d'acceptation :")
    print(f"    rappel >= 0,85      : {'oui' if foret['recall'] >= 0.85 else 'non'} "
          f"({foret['recall']:.3f})")
    print(f"    F2 >= 0,80          : {'oui' if foret['f2'] >= 0.80 else 'non'} "
          f"({foret['f2']:.3f})")
    print(f"    gain F2 >= +0,25    : {'oui' if gain >= 0.25 else 'non'} "
          f"({gain:+.3f})")
    print("\n  variables les plus importantes :")
    for nom, valeur in sorted(rapport["importances"].items(), key=lambda kv: -kv[1]):
        print(f"    {nom:<24} {valeur:.3f}")
    print()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Entraine le modele de prediction de panne.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--data", type=Path, help="CSV AI4I 2020")
    source.add_argument(
        "--synthetic", action="store_true", help="utilise un jeu synthetique (tests, demo)"
    )
    parser.add_argument("--n-synthetic", type=int, default=4_000)
    parser.add_argument("--model-dir", type=Path, default=RACINE / "models")
    parser.add_argument("--n-estimators", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42, help="graine du decoupage et du modele")
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument(
        "--metrics-out",
        type=Path,
        help="ecrit aussi les metriques du test dans ce fichier JSON (suivi DVC)",
    )
    parser.add_argument("--no-mlflow", action="store_true", help="ne pas journaliser dans MLflow")
    parser.add_argument(
        "--calibration",
        choices=CALIBRATION_METHODES,
        default="platt",
        help="calibration des probabilites (platt par defaut, isotonic ou none)",
    )
    return parser.parse_args()


def _ecrire_metriques(rapport: dict[str, Any], chemin: Path) -> None:
    """Ecrit un JSON plat lisible par `dvc metrics show` et par la CI."""
    contenu = {
        "threshold": rapport["threshold"],
        "calibration": rapport.get("calibration_method", "none"),
        **rapport["metrics"],
        "baseline_logistique_recall": rapport["baselines"]["logistique"]["recall"],
        "baseline_logistique_f2": rapport["baselines"]["logistique"]["f2"],
    }
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(contenu, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    args = _parse_args()

    if args.synthetic:
        df = make_synthetic(n=args.n_synthetic)
    elif args.data:
        df = load_ai4i(args.data)
    else:
        chemin_defaut = RACINE / "data" / "raw" / "ai4i2020.csv"
        if chemin_defaut.exists():
            df = load_ai4i(chemin_defaut)
        else:
            raise SystemExit(
                "Aucune donnee. Lancez python scripts/download_data.py "
                "ou utilisez --synthetic."
            )

    rapport = train_model(
        df,
        model_dir=args.model_dir,
        n_estimators=args.n_estimators,
        test_size=args.test_size,
        seed=args.seed,
        log_mlflow=not args.no_mlflow,
        calibration=args.calibration,
    )
    if args.metrics_out:
        _ecrire_metriques(rapport, args.metrics_out)
    _afficher(rapport)
    print(json.dumps({"threshold": rapport["threshold"], "metrics": rapport["metrics"]}))


if __name__ == "__main__":
    main()

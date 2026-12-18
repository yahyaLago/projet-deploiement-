"""Tests du suivi MLflow (TP5) : empreinte des donnees et journalisation.

MLflow est remplace par un faux module dans le test de journalisation : on
verifie les parametres et metriques envoyes sans ecrire de base ni lancer
l'interface MLflow. Le vrai `log_model` / rechargement se testent a la main
(voir README, section MLflow).
"""

from __future__ import annotations

import sys
import types
from contextlib import contextmanager

import pandas as pd

from predimaint.data import empreinte_donnees, make_synthetic
from predimaint.train import _log_mlflow


def test_empreinte_donnees_est_stable_et_sensible_aux_valeurs():
    df = make_synthetic(n=120, seed=4)
    empreinte = empreinte_donnees(df)

    assert len(empreinte) == 64
    assert empreinte == empreinte_donnees(df.copy())

    modifie = df.copy()
    modifie.loc[0, "torque_nm"] += 30.0
    assert empreinte_donnees(modifie) != empreinte


def test_empreinte_donnees_depend_des_colonnes():
    df = make_synthetic(n=50, seed=2)
    renomme = df.rename(columns={"torque_nm": "couple_nm"})
    assert empreinte_donnees(renomme) != empreinte_donnees(df)


def test_log_mlflow_journalise_l_empreinte_les_metriques_et_le_modele(monkeypatch):
    appels: dict = {"params": {}, "metrics": {}, "modele": None, "tracking": None}

    class ModeleFactice:
        n_estimators = 10
        min_samples_leaf = 2
        max_features = "sqrt"
        class_weight = "balanced_subsample"

        def predict(self, X):
            return [0] * len(X)

    @contextmanager
    def start_run(**kwargs):
        appels["run_name"] = kwargs.get("run_name")
        yield

    faux_mlflow = types.ModuleType("mlflow")
    faux_mlflow.set_tracking_uri = lambda uri: appels.__setitem__("tracking", uri)
    faux_mlflow.set_experiment = lambda nom: appels.__setitem__("experience", nom)
    faux_mlflow.start_run = start_run
    faux_mlflow.log_params = lambda params: appels["params"].update(params)
    faux_mlflow.log_metrics = lambda metrics: appels["metrics"].update(metrics)

    faux_sklearn = types.ModuleType("mlflow.sklearn")
    faux_sklearn.log_model = lambda modele, **kwargs: appels.__setitem__(
        "modele", (modele, kwargs)
    )
    faux_models = types.ModuleType("mlflow.models")
    faux_models.infer_signature = lambda X, y: "signature"

    faux_mlflow.sklearn = faux_sklearn
    faux_mlflow.models = faux_models
    monkeypatch.setitem(sys.modules, "mlflow", faux_mlflow)
    monkeypatch.setitem(sys.modules, "mlflow.sklearn", faux_sklearn)
    monkeypatch.setitem(sys.modules, "mlflow.models", faux_models)
    monkeypatch.delenv("PREDIMAINT_MLFLOW_URI", raising=False)

    modele = ModeleFactice()
    bundle = {
        "model": modele,
        "threshold": 0.31,
        "data_sha256": "empreinte-de-test",
        "metrics": {"f2": 0.858, "recall": 0.853},
    }
    rapport = {"baselines": {"logistique": {"f2": 0.5, "recall": 0.6}}}
    X_train = pd.DataFrame({"air_temperature_k": [298.0, 299.0]})

    _log_mlflow(bundle, rapport, X_train)

    assert appels["experience"] == "predimaint"
    assert appels["tracking"].startswith("sqlite:///")
    assert appels["params"]["data_sha256"] == "empreinte-de-test"
    assert appels["params"]["seuil"] == 0.31
    assert appels["metrics"]["test_f2"] == 0.858
    assert appels["metrics"]["baseline_logistique_f2"] == 0.5
    assert appels["modele"][0] is modele
    assert appels["modele"][1]["name"] == "model"

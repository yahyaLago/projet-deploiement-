"""Tests de l'entrainement, du bundle et de la prediction unitaire."""

from __future__ import annotations

import joblib
import numpy as np

from predimaint.data import make_synthetic
from predimaint.predict import Predictor
from predimaint.schemas import SensorReading
from predimaint.train import compute_metrics, train_model


def test_train_ecrit_un_bundle_complet(model_dir):
    bundle = joblib.load(model_dir / "model.joblib")
    for cle in (
        "model",
        "threshold",
        "features",
        "metrics",
        "importances",
        "reference",
        "calibration_method",
        "calibrator",
    ):
        assert cle in bundle
    assert 0.05 <= bundle["threshold"] <= 0.95
    assert set(bundle["metrics"]) >= {"f2", "recall", "precision", "pr_auc"}


def test_metriques_du_hasard_sont_nulles():
    """Un modele qui predit toujours 0 ne doit detecter aucune panne."""
    y = np.array([0, 0, 1, 1, 0, 1])
    probabilites = np.zeros(len(y))
    metriques = compute_metrics(y, probabilites, 0.5)
    assert metriques["recall"] == 0.0
    assert metriques["f2"] == 0.0


def test_predictor_distingue_un_releve_a_risque(modele_path):
    predictor = Predictor.load(modele_path)
    sain = SensorReading(
        product_type="M",
        air_temperature_k=298.0,
        process_temperature_k=308.5,
        rotational_speed_rpm=1_550,
        torque_nm=40.0,
        tool_wear_min=5,
    )
    use = SensorReading(
        product_type="L",
        air_temperature_k=300.0,
        process_temperature_k=302.0,
        rotational_speed_rpm=1_200,
        torque_nm=70.0,
        tool_wear_min=240,
    )
    score_sain = predictor.predict(sain)["failure_probability"]
    score_use = predictor.predict(use)["failure_probability"]
    assert 0 <= score_sain <= 1
    assert 0 <= score_use <= 1
    assert score_use > score_sain


def test_predictor_refuse_un_fichier_absent(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError):
        Predictor.load(tmp_path / "absent.joblib")


def test_donnees_synthetiques_ont_les_colonnes_attendues():
    df = make_synthetic(n=200, seed=3)
    assert list(df.columns) == [
        "udi",
        "product_id",
        "product_type",
        "air_temperature_k",
        "process_temperature_k",
        "rotational_speed_rpm",
        "torque_nm",
        "tool_wear_min",
        "machine_failure",
    ]
    assert df["machine_failure"].between(0, 1).all()


def test_train_sur_jeu_synthetique_produit_des_metriques_plausibles(tmp_path):
    df = make_synthetic(n=800, seed=5)
    # model_dir explicite : un test ne doit jamais ecraser le vrai modele
    # dans models/ (c'est arrive pendant la mise au point).
    rapport = train_model(df, model_dir=tmp_path, n_estimators=40, log_mlflow=False)
    assert 0 <= rapport["metrics"]["f2"] <= 1
    assert rapport["n_train"] > rapport["n_test"]
    assert rapport["threshold"] > 0
    assert (tmp_path / "model.joblib").exists()

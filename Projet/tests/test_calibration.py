"""Tests de la calibration des probabilites (Platt / isotone) et du bundle."""

from __future__ import annotations

import joblib
import numpy as np
import pytest

from predimaint.calibration import ajuster_calibrateur, appliquer_calibrateur, logit
from predimaint.data import make_synthetic
from predimaint.features import reading_to_frame
from predimaint.predict import Predictor
from predimaint.schemas import SensorReading
from predimaint.train import train_model

RELEVE = SensorReading(
    product_type="M",
    air_temperature_k=298.1,
    process_temperature_k=308.6,
    rotational_speed_rpm=1_551,
    torque_nm=42.8,
    tool_wear_min=20,
)


def _donnees_calibration() -> tuple[np.ndarray, np.ndarray]:
    """Probabilites brutes et cible synthetiques, avec les deux classes."""
    rng = np.random.default_rng(0)
    p = rng.uniform(0.0, 1.0, size=400)
    # La cible est plus probable quand p est grand (p^2), mais pas deterministe.
    y = (rng.uniform(0.0, 1.0, size=400) < p**2).astype(int)
    return p, y


def test_logit_borne_les_extremes():
    valeurs = logit([0.0, 0.5, 1.0])
    assert np.isfinite(valeurs).all()
    assert valeurs[0] < valeurs[1] < valeurs[2]


def test_platt_renvoie_des_probabilites_ordonnees_dans_zero_un():
    p, y = _donnees_calibration()
    calibrateur = ajuster_calibrateur(p, y, "platt")
    sortie = appliquer_calibrateur(calibrateur, p, "platt")
    assert sortie.shape == p.shape
    assert ((sortie >= 0) & (sortie <= 1)).all()
    ordre = np.argsort(p)
    assert np.all(np.diff(sortie[ordre]) >= -1e-9)


def test_isotonic_renvoie_des_probabilites_dans_zero_un():
    p, y = _donnees_calibration()
    calibrateur = ajuster_calibrateur(p, y, "isotonic")
    sortie = appliquer_calibrateur(calibrateur, p, "isotonic")
    assert ((sortie >= 0) & (sortie <= 1)).all()
    ordre = np.argsort(p)
    assert np.all(np.diff(sortie[ordre]) >= -1e-9)


def test_none_laisse_les_probabilites_brutes():
    p, y = _donnees_calibration()
    assert ajuster_calibrateur(p, y, "none") is None
    np.testing.assert_allclose(appliquer_calibrateur(None, p, "none"), p)
    # Un candidat sans calibrateur retombe aussi sur les probabilites brutes.
    np.testing.assert_allclose(appliquer_calibrateur(None, p, "platt"), p)


def test_methode_inconnue_refusee():
    p, y = _donnees_calibration()
    with pytest.raises(ValueError, match="Calibration inconnue"):
        ajuster_calibrateur(p, y, "temperature")


def test_train_model_enregistre_le_calibrateur_platt(model_dir):
    bundle = joblib.load(model_dir / "model.joblib")
    assert bundle["calibration_method"] == "platt"
    assert bundle["calibrator"] is not None


def test_train_model_accepte_none_et_isotonic(tmp_path):
    df = make_synthetic(n=400, seed=7)

    rapport_none = train_model(
        df,
        model_dir=tmp_path / "none",
        n_estimators=15,
        log_mlflow=False,
        calibration="none",
    )
    bundle_none = joblib.load(tmp_path / "none" / "model.joblib")
    assert rapport_none["calibration_method"] == "none"
    assert bundle_none["calibration_method"] == "none"
    assert bundle_none["calibrator"] is None

    rapport_iso = train_model(
        df,
        model_dir=tmp_path / "isotonic",
        n_estimators=15,
        log_mlflow=False,
        calibration="isotonic",
    )
    bundle_iso = joblib.load(tmp_path / "isotonic" / "model.joblib")
    assert rapport_iso["calibration_method"] == "isotonic"
    assert bundle_iso["calibrator"] is not None


def test_predictor_applique_le_calibrateur(modele_path):
    predictor = Predictor.load(modele_path)
    assert predictor.info["calibration"] == "platt"

    brute = predictor.model.predict_proba(reading_to_frame(RELEVE))[:, 1]
    attendue = appliquer_calibrateur(predictor.calibrator, brute, "platt")[0]
    resultat = predictor.predict(RELEVE)
    assert resultat["failure_probability"] == round(float(attendue), 4)


def test_bundle_ancien_sans_calibrateur_reste_lisible(modele_path, tmp_path):
    bundle = joblib.load(modele_path)
    bundle.pop("calibrator", None)
    bundle.pop("calibration_method", None)
    ancien = tmp_path / "ancien.joblib"
    joblib.dump(bundle, ancien)

    predictor = Predictor.load(ancien)
    assert predictor.info["calibration"] == "none"
    resultat = predictor.predict(RELEVE)
    assert 0 <= resultat["failure_probability"] <= 1

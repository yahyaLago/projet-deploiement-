"""Tests de l'API : contrat HTTP, securite, erreurs, cas nominal."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from predimaint.api import app
from predimaint.schemas import SensorReading

CLE = "cle-de-test"
RELEVE = {
    "product_type": "M",
    "air_temperature_k": 298.1,
    "process_temperature_k": 308.6,
    "rotational_speed_rpm": 1_551,
    "torque_nm": 42.8,
    "tool_wear_min": 0,
}


@pytest.fixture()
def client(modele_path, tmp_path, monkeypatch):
    """Client dont le modele est celui du jeu synthetique."""
    monkeypatch.setenv("PREDIMAINT_MODEL_PATH", str(modele_path))
    monkeypatch.setenv("PREDIMAINT_API_KEY", CLE)
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index"))
    with TestClient(app) as test_client:
        yield test_client


def _entetes(cle: str | None = CLE) -> dict[str, str]:
    return {} if cle is None else {"X-API-Key": cle}


def test_health_public_et_modele_charge(client):
    reponse = client.get("/health")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["status"] == "ok"
    assert corps["model_loaded"] is True
    assert "version" in corps


def test_predict_nominal(client):
    reponse = client.post("/predict", json=RELEVE, headers=_entetes())
    assert reponse.status_code == 200
    corps = reponse.json()
    assert 0 <= corps["failure_probability"] <= 1
    assert corps["alert_level"] in {"low", "medium", "high"}
    assert corps["prediction"] in {0, 1}
    assert isinstance(corps["top_factors"], list)
    assert 0 <= corps["threshold"] <= 1


def test_predict_sans_cle_refuse(client):
    assert client.post("/predict", json=RELEVE).status_code == 401


def test_predict_mauvaise_cle_refusee(client):
    assert client.post("/predict", json=RELEVE, headers=_entetes("mauvaise")).status_code == 401


def test_predict_valeur_hors_bornes_refusee(client):
    invalide = dict(RELEVE, torque_nm=10_000)
    assert client.post("/predict", json=invalide, headers=_entetes()).status_code == 422


def test_predict_champ_manquant_refuse(client):
    incomplet = dict(RELEVE)
    incomplet.pop("air_temperature_k")
    assert client.post("/predict", json=incomplet, headers=_entetes()).status_code == 422


def test_model_expose_les_metadonnees(client):
    reponse = client.get("/model")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["threshold"] >= 0
    assert "f2" in corps["metrics"]
    assert corps["features"]


def test_api_sans_modele_repond_503(tmp_path, monkeypatch):
    """Sans artefact, /health reste lisible mais /predict refuse proprement."""
    monkeypatch.setenv("PREDIMAINT_MODEL_PATH", str(tmp_path / "absent.joblib"))
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index"))
    with TestClient(app) as sans_modele:
        assert sans_modele.get("/health").json()["model_loaded"] is False
        reponse = sans_modele.post("/predict", json=RELEVE, headers=_entetes())
        assert reponse.status_code == 503
        assert "Modele non charge" in reponse.json()["detail"]


def test_schemas_et_api_utilisent_les_memes_bornes():
    """Garde-fou : le schema refuse bien une temperature negative."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        SensorReading(**dict(RELEVE, air_temperature_k=-5))
    assert os.environ["PREDIMAINT_API_KEY"] == CLE

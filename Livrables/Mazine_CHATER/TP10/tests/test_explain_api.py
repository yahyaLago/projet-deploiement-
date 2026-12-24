"""TP10 - sprint 2 : la route POST /v1/explain."""
import pytest
from fastapi.testclient import TestClient

from maintai.api.main import app

HEADERS = {"X-API-Key": "test-key"}
RELEVE = {
    "temperature_c": 72.5,
    "vibration_mm_s": 6.1,
    "load_pct": 85.0,
    "runtime_hours": 15_000,
}


def test_explain_retourne_une_decomposition_exacte(client):
    r = client.post("/v1/explain", json=RELEVE, headers=HEADERS)
    assert r.status_code == 200
    corps = r.json()
    total = corps["base"] + sum(c["contribution"] for c in corps["contributions"])
    assert total == pytest.approx(corps["logit"], abs=0.002)
    assert 0 <= corps["failure_probability"] <= 1
    assert isinstance(corps["alert"], bool)


def test_explain_et_predict_donnent_la_meme_probabilite(client):
    prediction = client.post("/v1/predict", json=RELEVE, headers=HEADERS).json()
    explication = client.post("/v1/explain", json=RELEVE, headers=HEADERS).json()
    assert prediction["failure_probability"] == explication["failure_probability"]
    assert prediction["threshold"] == explication["threshold"]
    assert prediction["alert"] == explication["alert"]


def test_explain_sans_cle_est_refuse(client):
    assert client.post("/v1/explain", json=RELEVE).status_code == 401


def test_explain_503_sans_modele(settings_env, monkeypatch, tmp_path):
    monkeypatch.setenv("MAINTAI_MODELS_DIR", str(tmp_path / "empty"))
    with TestClient(app) as c:
        r = c.post("/v1/explain", json=RELEVE, headers=HEADERS)
    assert r.status_code == 503


def test_explain_est_documente_dans_openapi(client):
    assert "/v1/explain" in client.get("/openapi.json").json()["paths"]

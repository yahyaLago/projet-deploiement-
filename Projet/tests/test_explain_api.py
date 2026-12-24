"""Tests de la route POST /explain (TP10), hors ligne."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from predimaint.api import app

CLE = "cle-de-test"
RELEVE = {
    "product_type": "L",
    "air_temperature_k": 300.0,
    "process_temperature_k": 302.0,
    "rotational_speed_rpm": 1_200,
    "torque_nm": 70.0,
    "tool_wear_min": 240,
}


@pytest.fixture()
def client(modele_path, tmp_path, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_MODEL_PATH", str(modele_path))
    monkeypatch.setenv("PREDIMAINT_API_KEY", CLE)
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index"))
    with TestClient(app) as test_client:
        yield test_client


def _entetes(cle: str | None = CLE) -> dict[str, str]:
    return {} if cle is None else {"X-API-Key": cle}


def test_explain_est_coherent_avec_predict(client):
    prediction = client.post("/predict", json=RELEVE, headers=_entetes()).json()
    reponse = client.post("/explain", json=RELEVE, headers=_entetes())
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["failure_probability"] == prediction["failure_probability"]
    assert corps["threshold"] == prediction["threshold"]
    assert corps["alert"] == (prediction["prediction"] == 1)
    assert corps["alert_level"] == prediction["alert_level"]
    assert corps["model_version"] == prediction["model_version"]


def test_explain_retourne_une_explication_complete(client):
    corps = client.post("/explain", json=RELEVE, headers=_entetes()).json()
    assert corps["method"] == "effet_de_retrait_valeur_moyenne"
    assert corps["additive"] is False
    total = corps["base_probability"] + sum(
        item["contribution"] for item in corps["contributions"]
    )
    assert total + corps["residual"] == pytest.approx(
        corps["failure_probability"], abs=0.002
    )
    assert corps["contributions"][0]["feature"] == "wear_torque"
    assert corps["contributions"][0]["contribution"] > 0
    assert len(corps["global_importance"]) == 10
    assert sum(corps["global_importance"].values()) == pytest.approx(1.0, abs=0.01)


def test_explain_est_invariant_a_l_ordre_des_champs(client):
    inverse = dict(reversed(list(RELEVE.items())))
    a = client.post("/explain", json=RELEVE, headers=_entetes()).json()
    b = client.post("/explain", json=inverse, headers=_entetes()).json()
    assert a == b


def test_explain_sans_cle_ou_mauvaise_cle_refuse(client):
    assert client.post("/explain", json=RELEVE).status_code == 401
    assert (
        client.post("/explain", json=RELEVE, headers=_entetes("mauvaise")).status_code
        == 401
    )


def test_explain_valeur_hors_bornes_refusee(client):
    invalide = dict(RELEVE, torque_nm=10_000)
    assert client.post("/explain", json=invalide, headers=_entetes()).status_code == 422


def test_explain_sans_modele_repond_503(tmp_path, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_MODEL_PATH", str(tmp_path / "absent.joblib"))
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index"))
    with TestClient(app) as sans_modele:
        reponse = sans_modele.post("/explain", json=RELEVE, headers=_entetes())
        assert reponse.status_code == 503
        assert "Modele non charge" in reponse.json()["detail"]


def test_explain_est_documente(client):
    racine = client.get("/").json()
    assert "/explain" in racine["endpoints"]
    assert "/explain" in client.get("/openapi.json").json()["paths"]

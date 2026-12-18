"""Tests de la supervision : compteurs de requetes et journal des predictions."""

from __future__ import annotations

import json

from predimaint.monitoring import RequestStats, log_prediction


def test_request_stats_vides_renvoient_des_zeros():
    assert RequestStats().summary() == {
        "requests": 0,
        "errors": 0,
        "mean_latency_ms": 0.0,
        "max_latency_ms": 0.0,
        "by_status": {},
    }


def test_request_stats_compte_les_codes_et_les_erreurs_5xx():
    stats = RequestStats()
    stats.record(200, 10.0)
    stats.record(500, 30.0)
    stats.record(404, 20.0)
    stats.record(422, 20.0)

    resume = stats.summary()
    assert resume["requests"] == 4
    assert resume["errors"] == 1
    assert resume["mean_latency_ms"] == 20.0
    assert resume["max_latency_ms"] == 30.0
    assert resume["by_status"] == {"200": 1, "404": 1, "422": 1, "500": 1}


def test_log_prediction_ajoute_une_ligne_json_exploitable(tmp_path):
    chemin = tmp_path / "sous" / "predictions.jsonl"
    releve = {
        "product_type": "M",
        "air_temperature_k": 298.1,
        "process_temperature_k": 308.6,
        "rotational_speed_rpm": 1551,
        "torque_nm": 42.8,
        "tool_wear_min": 0,
    }
    resultat = {
        "failure_probability": 0.055,
        "alert_level": "low",
        "prediction": 0,
        "likely_mode": "TWF",
    }
    log_prediction(chemin, releve, resultat)
    log_prediction(chemin, releve, resultat)

    lignes = chemin.read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 2
    ligne = json.loads(lignes[0])
    assert ligne["product_type"] == "M"
    assert ligne["failure_probability"] == 0.055
    assert ligne["alert_level"] == "low"
    assert ligne["likely_mode"] == "TWF"
    assert "time" in ligne and ligne["time"].endswith("Z")
    # Le journal ne contient ni cle ni donnee personnelle.
    assert "api_key" not in ligne

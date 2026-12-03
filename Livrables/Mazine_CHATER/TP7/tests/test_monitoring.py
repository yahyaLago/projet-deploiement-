"""Tests de la surveillance : journal des requêtes, compteurs, journal des prédictions, dérive."""
import json
import logging

import pandas as pd

from maintai.dataset import make_dataset
from maintai.drift import drift_report, mean_shift
from maintai.drift import main as drift_main
from maintai.monitoring import RequestStats

READING = {"temperature_c": 72.5, "vibration_mm_s": 6.1, "load_pct": 85.0, "runtime_hours": 15000}
KEY = {"X-API-Key": "test-key"}


def test_each_request_is_logged_with_its_status_and_duration(client, caplog):
    with caplog.at_level(logging.INFO, logger="maintai"):
        client.get("/health")
    line = next(r.getMessage() for r in caplog.records if r.name == "maintai")
    assert line.startswith("GET /health 200 ") and line.endswith(" ms")


def test_stats_count_requests_and_server_errors(client):
    before = client.get("/stats").json()
    client.get("/health")
    client.post("/v1/predict", json=READING)            # 401 : erreur du client, pas du serveur
    after = client.get("/stats").json()
    assert after["requests"] == before["requests"] + 3  # le premier /stats compte aussi
    assert after["errors"] == before["errors"]
    assert after["by_status"]["401"] >= 1


def test_each_prediction_is_written_to_the_log(client, settings_env):
    log = settings_env / "logs" / "predictions.jsonl"
    n = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
    r = client.post("/v1/predict", json=READING, headers=KEY)
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == n + 1
    last = json.loads(lines[-1])
    assert last["temperature_c"] == 72.5
    assert last["failure_probability"] == r.json()["failure_probability"]


def test_mean_shift_is_zero_on_the_same_data():
    df = make_dataset(1000, seed=0)
    assert mean_shift(df.temperature_c, df.temperature_c) == 0


def test_hotter_machines_drift_on_temperature_only():
    reference = make_dataset(5000, seed=0)
    current = make_dataset(200, seed=1)
    current["temperature_c"] += 15                      # 1,5 écart-type (σ = 10 °C)
    report = drift_report(reference, current)
    assert report["temperature_c"]["drift"]
    assert not any(r["drift"] for f, r in report.items() if f != "temperature_c")


def test_stats_keep_the_slowest_request():
    stats = RequestStats()
    for ms in (2, 3, 40, 2.5):
        stats.record(200, ms)
    summary = stats.summary()
    assert summary["mean_latency_ms"] == 11.9   # 47,5 / 4 : la moyenne lisse le pic
    assert summary["max_latency_ms"] == 40.0    # 2 ; 3 ; 40 ; 2,5 -> maximum 40


def test_drift_last_option_compares_the_recent_window(settings_env, capsys):
    log = settings_env / "logs" / "predictions.jsonl"
    log.parent.mkdir(exist_ok=True)
    normaux = make_dataset(200, seed=1)
    chauds = make_dataset(40, seed=2)
    chauds["temperature_c"] += 15
    pd.concat([normaux, chauds]).to_json(log, orient="records", lines=True)

    assert drift_main() == 0                    # 40 chauds noyés dans 240 relevés
    assert drift_main(["--last", "40"]) == 1    # la fenêtre récente, elle, dérive
    assert "DÉRIVE" in capsys.readouterr().out
    log.unlink()


def test_drift_command_exit_code(settings_env, capsys):
    log = settings_env / "logs" / "predictions.jsonl"
    log.parent.mkdir(exist_ok=True)
    normal = make_dataset(100, seed=1)
    log.write_text(normal.to_json(orient="records", lines=True), encoding="utf-8")
    assert drift_main() == 0
    normal["temperature_c"] += 15
    log.write_text(normal.to_json(orient="records", lines=True), encoding="utf-8")
    assert drift_main() == 1
    assert "DÉRIVE" in capsys.readouterr().out
    log.unlink()

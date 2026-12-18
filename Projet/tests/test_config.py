"""Tests de la configuration lue dans l'environnement."""

from __future__ import annotations

from predimaint.config import RACINE, get_settings


def test_valeurs_par_defaut_et_chemins_relatifs(monkeypatch):
    for variable in (
        "PREDIMAINT_API_KEY",
        "PREDIMAINT_ADMIN_KEY",
        "PREDIMAINT_MODEL_PATH",
        "PREDIMAINT_DOCS_DIR",
        "PREDIMAINT_DATA_PATH",
        "PREDIMAINT_INDEX_DIR",
        "PREDIMAINT_LOGS_DIR",
        "PREDIMAINT_CORS_ORIGINS",
        "PREDIMAINT_LLM_ENABLED",
        "PREDIMAINT_LLM_URL",
        "PREDIMAINT_LLM_MODEL",
        "PREDIMAINT_EMBED_MODEL",
    ):
        monkeypatch.delenv(variable, raising=False)

    settings = get_settings()
    assert settings.api_key is None
    assert settings.admin_key is None
    assert settings.docs_dir == RACINE / "docs" / "fiches"
    assert settings.model_path == RACINE / "models" / "model.joblib"
    assert settings.index_dir == RACINE / "index"
    assert settings.predictions_log == RACINE / "logs" / "predictions.jsonl"
    assert settings.cors_origins == ("http://localhost:5500", "http://127.0.0.1:5500")
    assert settings.llm_enabled is True
    assert settings.llm_model == "qwen2.5:1.5b"
    assert settings.embed_model == "qwen3-embedding:0.6b"


def test_variables_personnalisees(monkeypatch, tmp_path):
    monkeypatch.setenv("PREDIMAINT_API_KEY", "technicien")
    monkeypatch.setenv("PREDIMAINT_ADMIN_KEY", "admin")
    monkeypatch.setenv("PREDIMAINT_DOCS_DIR", str(tmp_path / "fiches"))
    monkeypatch.setenv("PREDIMAINT_CORS_ORIGINS", " http://a.test , http://b.test ,")
    monkeypatch.setenv("PREDIMAINT_LLM_ENABLED", "non")
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))

    settings = get_settings()
    assert settings.api_key == "technicien"
    assert settings.admin_key == "admin"
    assert settings.docs_dir == tmp_path / "fiches"
    assert settings.cors_origins == ("http://a.test", "http://b.test")
    assert settings.llm_enabled is False
    assert settings.predictions_log == tmp_path / "logs" / "predictions.jsonl"


def test_booleen_llm_accepte_plusieurs_ecritures(monkeypatch):
    cas = [
        ("1", True),
        ("true", True),
        ("oui", True),
        ("0", False),
        ("false", False),
        ("non", False),
        ("", False),
    ]
    for valeur, attendu in cas:
        monkeypatch.setenv("PREDIMAINT_LLM_ENABLED", valeur)
        assert get_settings().llm_enabled is attendu, valeur

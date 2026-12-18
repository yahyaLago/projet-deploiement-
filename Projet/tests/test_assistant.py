"""Tests de l'assistant documentaire : recherche, sources, contrat HTTP."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from predimaint.api import app
from predimaint.config import RACINE
from predimaint.rag import Assistant

FICHES = RACINE / "docs" / "fiches"
CLE = "cle-de-test"


@pytest.fixture(scope="module")
def assistant() -> Assistant:
    return Assistant(FICHES)


def test_les_cinq_modes_sont_indexes(assistant):
    modes = {passage.mode for passage in assistant.passages}
    assert {"TWF", "HDF", "PWF", "OSF", "RNF"} <= modes
    # La fiche administrative reservee a l'admin est aussi indexee (mode TARIFS).
    assert "TARIFS" in modes


@pytest.mark.parametrize(
    ("question", "mode_attendu"),
    [
        ("usure de l'outil, faut-il changer la plaquette ?", "TWF"),
        ("temperature trop elevee, probleme de refroidissement", "HDF"),
        ("puissance hors plage, disjonctions repetees", "PWF"),
        ("surcharge mecanique, deformation de la transmission", "OSF"),
    ],
)
def test_la_recherche_trouve_le_bon_mode(assistant, question, mode_attendu):
    resultats = assistant.search(question, k=3)
    assert resultats, f"aucun resultat pour {question!r}"
    assert resultats[0]["mode"] == mode_attendu


def test_le_filtre_par_mode_ne_renvoie_que_ce_mode(assistant):
    resultats = assistant.search("temperature processus", mode="HDF", k=5)
    assert resultats
    assert {r["mode"] for r in resultats} == {"HDF"}


def test_la_reponse_cite_sa_source(assistant):
    reponse = assistant.answer("temperatures proches, vitesse basse")
    assert reponse["sources"]
    meilleur = reponse["sources"][0]
    assert meilleur["document"].endswith(".md")
    assert meilleur["section"]
    assert meilleur["document"] in reponse["answer"]
    assert meilleur["section"] in reponse["answer"]
    assert "Source :" in reponse["answer"]


def test_question_sans_rapport_ne_donne_pas_de_source(assistant):
    """Pas de terme commun : on l'assume plutot que d'inventer un extrait."""
    reponse = assistant.answer("zzzz xxxx")
    assert reponse["sources"] == []
    assert "Aucune fiche" in reponse["answer"]


def test_dossier_vide_leve_une_erreur(tmp_path):
    with pytest.raises(FileNotFoundError):
        Assistant(tmp_path)


@pytest.fixture()
def client(modele_path, tmp_path, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_MODEL_PATH", str(modele_path))
    monkeypatch.setenv("PREDIMAINT_API_KEY", CLE)
    monkeypatch.setenv("PREDIMAINT_DOCS_DIR", str(FICHES))
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index"))
    with TestClient(app) as test_client:
        yield test_client


def test_assistant_http_nominal(client):
    reponse = client.post(
        "/assistant",
        json={"question": "Comment verifier la dissipation thermique ?"},
        headers={"X-API-Key": CLE},
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["answer"]
    assert corps["sources"]
    assert {"document", "section", "mode", "extrait", "score"} <= set(corps["sources"][0])


def test_assistant_http_avec_mode_impose(client):
    reponse = client.post(
        "/assistant",
        json={"question": "quelle procedure ?", "failure_mode": "PWF"},
        headers={"X-API-Key": CLE},
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["sources"]
    assert {source["mode"] for source in corps["sources"]} == {"PWF"}


def test_assistant_http_sans_cle_refuse(client):
    reponse = client.post("/assistant", json={"question": "procedure TWF ?"})
    assert reponse.status_code == 401


def test_assistant_http_mode_invalide_refuse(client):
    reponse = client.post(
        "/assistant",
        json={"question": "procedure ?", "failure_mode": "XYZ"},
        headers={"X-API-Key": CLE},
    )
    assert reponse.status_code == 422


def test_assistant_http_question_vide_refusee(client):
    reponse = client.post(
        "/assistant",
        json={"question": "  "},
        headers={"X-API-Key": CLE},
    )
    assert reponse.status_code == 422


def test_assistant_sans_fiches_repond_503(modele_path, tmp_path, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_MODEL_PATH", str(modele_path))
    monkeypatch.setenv("PREDIMAINT_API_KEY", CLE)
    monkeypatch.setenv("PREDIMAINT_DOCS_DIR", str(tmp_path / "absent"))
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index"))
    with TestClient(app) as sans_fiches:
        reponse = sans_fiches.post(
            "/assistant",
            json={"question": "procedure TWF ?"},
            headers={"X-API-Key": CLE},
        )
        assert reponse.status_code == 503


def test_predict_expose_le_mode_probable(client):
    """Releve tres use : la regle physique propose TWF pour orienter la fiche."""
    releve = {
        "product_type": "M",
        "air_temperature_k": 298.1,
        "process_temperature_k": 308.6,
        "rotational_speed_rpm": 1_551,
        "torque_nm": 42.8,
        "tool_wear_min": 240,
    }
    reponse = client.post("/predict", json=releve, headers={"X-API-Key": CLE})
    assert reponse.status_code == 200
    assert reponse.json()["likely_mode"] == "TWF"


def test_predict_releve_sain_sans_mode(client):
    releve = {
        "product_type": "L",
        "air_temperature_k": 298.1,
        "process_temperature_k": 308.6,
        "rotational_speed_rpm": 1_551,
        "torque_nm": 42.8,
        "tool_wear_min": 0,
    }
    reponse = client.post("/predict", json=releve, headers={"X-API-Key": CLE})
    assert reponse.status_code == 200
    assert reponse.json()["likely_mode"] is None


def test_les_fiches_sont_dans_le_depot():
    """Garde-fou : sans les fiches, l'image Docker n'aurait rien a indexer."""
    fichiers = sorted(p.name for p in Path(FICHES).glob("*.md"))
    assert len(fichiers) == 6
    assert "tarifs-pieces.md" in fichiers

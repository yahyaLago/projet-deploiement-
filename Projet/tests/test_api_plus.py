"""Tests HTTP des briques TP2/TP7/TP8/TP9 : CORS, stats, derive, roles, LLM."""

from __future__ import annotations

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from predimaint.api import (
    app,
    get_embedder,
    get_generator,
    get_incident_llm,
    stats,
)
from predimaint.config import get_settings
from predimaint.rag import PAS_TROUVE
from predimaint.rag_index import EmbeddingError

CLE = "cle-de-test"
CLE_ADMIN = "cle-admin-test"
FICHES = get_settings().docs_dir
RELEVE = {
    "product_type": "M",
    "air_temperature_k": 298.1,
    "process_temperature_k": 308.6,
    "rotational_speed_rpm": 1_551,
    "torque_nm": 42.8,
    "tool_wear_min": 0,
}
ENTETES_CSV = (
    "UDI,Product ID,Type,Air temperature [K],Process temperature [K],"
    "Rotational speed [rpm],Torque [Nm],Tool wear [min],Machine failure\n"
)


@pytest.fixture(autouse=True)
def compteurs_remis_a_zero():
    stats.requests = 0
    stats.errors = 0
    stats.total_ms = 0.0
    stats.max_ms = 0.0
    stats.by_status.clear()
    yield


@pytest.fixture()
def override():
    """Remplace une dependance FastAPI le temps d'un test (faux LLM, embeddings)."""

    def appliquer(dependance, valeur):
        app.dependency_overrides[dependance] = lambda: valeur

    yield appliquer
    app.dependency_overrides.clear()


@pytest.fixture()
def client(modele_path, tmp_path, monkeypatch, override):
    monkeypatch.setenv("PREDIMAINT_MODEL_PATH", str(modele_path))
    monkeypatch.setenv("PREDIMAINT_API_KEY", CLE)
    monkeypatch.setenv("PREDIMAINT_ADMIN_KEY", CLE_ADMIN)
    monkeypatch.setenv("PREDIMAINT_DOCS_DIR", str(FICHES))
    monkeypatch.setenv("PREDIMAINT_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setenv("PREDIMAINT_DATA_PATH", str(tmp_path / "absent.csv"))
    monkeypatch.setenv("PREDIMAINT_LLM_ENABLED", "0")
    with TestClient(app) as test_client:
        yield test_client


def _entetes(cle: str = CLE) -> dict[str, str]:
    return {"X-API-Key": cle}


# ---------------------------------------------------------------------------
# Carte du service, CORS (TP2), compteurs et journal (TP7)
# ---------------------------------------------------------------------------


def test_racine_liste_les_endpoints(client):
    corps = client.get("/").json()
    assert corps["service"] == "PrediMaint"
    for endpoint in ("/predict", "/assistant", "/assistant/reindex", "/incident",
                     "/me", "/stats", "/drift", "/dataset/summary"):
        assert endpoint in corps["endpoints"]


def test_me_identifie_le_role_associe_a_la_cle(client):
    """La console web lit /me pour afficher le role et ses droits."""
    technicien = client.get("/me", headers=_entetes())
    assert technicien.status_code == 200
    assert technicien.json() == {"nom": "technicien", "role": "technicien"}

    admin = client.get("/me", headers=_entetes(CLE_ADMIN))
    assert admin.status_code == 200
    assert admin.json() == {"nom": "admin", "role": "admin"}

    assert client.get("/me", headers=_entetes("mauvaise")).status_code == 401
    assert client.get("/me").status_code == 401


def test_cors_autorise_le_client_web_local(client):
    origine = "http://localhost:5500"
    reponse = client.options(
        "/health",
        headers={"Origin": origine, "Access-Control-Request-Method": "GET"},
    )
    assert reponse.status_code == 200
    assert reponse.headers.get("access-control-allow-origin") == origine


def test_cors_refuse_une_origine_inconnue(client):
    reponse = client.options(
        "/health",
        headers={"Origin": "http://site-inconnu.example", "Access-Control-Request-Method": "GET"},
    )
    assert reponse.headers.get("access-control-allow-origin") != "http://site-inconnu.example"


def test_rate_limit_par_utilisateur_renvoie_429(client, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_RATE_LIMIT", "2")
    for _ in range(2):
        assert client.post("/predict", json=RELEVE, headers=_entetes()).status_code == 200

    refus = client.post("/predict", json=RELEVE, headers=_entetes())
    assert refus.status_code == 429
    assert int(refus.headers["Retry-After"]) >= 1
    assert "technicien" in refus.json()["detail"]
    # Le quota est par utilisateur : la cle admin garde son propre compteur.
    assert (
        client.post("/predict", json=RELEVE, headers=_entetes(CLE_ADMIN)).status_code == 200
    )
    assert client.get("/stats").json()["by_status"]["429"] == 1


def test_cles_par_utilisateur_roles_et_quotas(client, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_RATE_LIMIT", "2")
    monkeypatch.setenv(
        "PREDIMAINT_API_KEYS", "alice:technicien:cle-alice,bob:admin:cle-bob"
    )
    # Alice (technicien) : prediction + assistant, puis quota epuise.
    assert (
        client.post("/predict", json=RELEVE, headers=_entetes("cle-alice")).status_code
        == 200
    )
    reponse = client.post(
        "/assistant",
        json={"question": "combien coute un roulement 6205 ?", "use_llm": False},
        headers=_entetes("cle-alice"),
    )
    assert reponse.status_code == 200
    assert reponse.json()["role"] == "technicien"
    assert all(s["document"] != "tarifs-pieces.md" for s in reponse.json()["sources"])
    assert (
        client.post("/predict", json=RELEVE, headers=_entetes("cle-alice")).status_code
        == 429
    )

    # Bob (admin) n'est pas impacte par le quota d'Alice et voit les tarifs.
    reponse = client.post(
        "/assistant",
        json={"question": "combien coute un roulement 6205 ?", "use_llm": False},
        headers=_entetes("cle-bob"),
    )
    assert reponse.status_code == 200
    assert reponse.json()["role"] == "admin"
    assert "tarifs-pieces.md" in {s["document"] for s in reponse.json()["sources"]}
    assert (
        client.post("/predict", json=RELEVE, headers=_entetes("inconnue")).status_code
        == 401
    )


def test_cle_utilisateur_admin_seule_peut_reindexer(client, override, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_RATE_LIMIT", "0")
    monkeypatch.setenv(
        "PREDIMAINT_API_KEYS", "alice:technicien:cle-alice,bob:admin:cle-bob"
    )

    def faux_embedder(textes: list[str]) -> np.ndarray:
        return np.ones((len(textes), 4), dtype=np.float32)

    override(get_embedder, faux_embedder)
    assert (
        client.post("/assistant/reindex", headers=_entetes("cle-alice")).status_code
        == 403
    )
    assert (
        client.post("/assistant/reindex", headers=_entetes("cle-bob")).status_code
        == 200
    )


def test_stats_compte_les_requetes_et_les_codes(client):
    assert client.get("/health").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.post("/predict", json=RELEVE, headers=_entetes()).status_code == 200
    assert client.post("/predict", json=RELEVE).status_code == 401

    resume = client.get("/stats").json()
    assert resume["requests"] == 4
    assert resume["errors"] == 0
    assert resume["by_status"] == {"200": 3, "401": 1}
    assert resume["mean_latency_ms"] >= 0
    assert resume["max_latency_ms"] >= resume["mean_latency_ms"]


def test_predict_journalise_pour_la_derive(client):
    assert client.post("/predict", json=RELEVE, headers=_entetes()).status_code == 200
    journal = get_settings().predictions_log
    assert journal.exists()
    lignes = [
        json.loads(ligne)
        for ligne in journal.read_text(encoding="utf-8").splitlines()
        if ligne
    ]
    assert len(lignes) == 1
    assert lignes[0]["product_type"] == "M"
    assert lignes[0]["tool_wear_min"] == 0
    assert "failure_probability" in lignes[0]
    assert "alert_level" in lignes[0]

    rapport = client.get("/drift").json()
    assert rapport["n_releves"] == 1
    assert rapport["suffisant"] is False
    assert rapport["derive"] is False
    assert rapport["limit"] == 0.5


def test_predict_reste_servi_si_le_journal_est_inaccessible(client, monkeypatch):
    def journal_en_panne(chemin, releve, resultat):
        raise OSError("disque en lecture seule")

    monkeypatch.setattr("predimaint.api.log_prediction", journal_en_panne)
    reponse = client.post("/predict", json=RELEVE, headers=_entetes())
    assert reponse.status_code == 200
    assert "failure_probability" in reponse.json()


def test_drift_sans_journal(client):
    rapport = client.get("/drift").json()
    assert rapport["n_releves"] == 0
    assert rapport["suffisant"] is False


# ---------------------------------------------------------------------------
# Apercu du jeu de donnees (onglet Donnees)
# ---------------------------------------------------------------------------


def test_dataset_summary_sans_donnees_renvoie_503(client):
    reponse = client.get("/dataset/summary")
    assert reponse.status_code == 503
    assert "download_data" in reponse.json()["detail"]


def test_dataset_summary_avec_un_petit_csv(client, tmp_path, monkeypatch):
    chemin = tmp_path / "ai4i.csv"
    chemin.write_text(
        ENTETES_CSV
        + "1,P1,M,298.0,308.0,1500,40.0,10,0\n"
        + "2,P2,L,300.0,302.0,1200,70.0,240,1\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PREDIMAINT_DATA_PATH", str(chemin))
    reponse = client.get("/dataset/summary")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["rows"] == 2
    assert corps["failure_rate"] == 0.5
    assert corps["numeric"]["air_temperature_k"]["mean"] == 299.0
    assert len(corps["sample"]) == 2
    assert "air_temperature_k" in corps["sample"][0]


# ---------------------------------------------------------------------------
# Assistant : roles et refus
# ---------------------------------------------------------------------------


def test_assistant_http_technicien_ne_voit_pas_les_tarifs(client):
    reponse = client.post(
        "/assistant",
        json={"question": "combien coute un roulement 6205 ?", "use_llm": False},
        headers=_entetes(),
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["role"] == "technicien"
    assert all(s["document"] != "tarifs-pieces.md" for s in corps["sources"])


def test_assistant_http_admin_voit_les_tarifs(client):
    reponse = client.post(
        "/assistant",
        json={"question": "combien coute un roulement 6205 ?", "use_llm": False},
        headers=_entetes(CLE_ADMIN),
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["role"] == "admin"
    assert corps["refused"] is False
    assert "tarifs-pieces.md" in {s["document"] for s in corps["sources"]}


def test_assistant_http_refuse_hors_corpus(client):
    reponse = client.post(
        "/assistant",
        json={"question": "zzzz xxxx"},
        headers=_entetes(),
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["refused"] is True
    assert corps["sources"] == []
    assert PAS_TROUVE in corps["answer"]


def test_assistant_http_avec_faux_generator(client, override):
    def faux_generator(consigne: str) -> str:
        assert "<document source=" in consigne
        return json.dumps(
            {
                "answer": "Controler la dissipation thermique.",
                "sources": ["hdf-dissipation-thermique.md"],
            }
        )

    override(get_generator, faux_generator)
    reponse = client.post(
        "/assistant",
        json={"question": "Comment verifier la dissipation thermique ?"},
        headers=_entetes(),
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["generated"] is True
    assert corps["answer"] == "Controler la dissipation thermique."
    assert {s["document"] for s in corps["sources"]} == {"hdf-dissipation-thermique.md"}


# ---------------------------------------------------------------------------
# Reindexation : role admin obligatoire (403 sinon)
# ---------------------------------------------------------------------------


def test_reindex_est_reserve_a_l_admin(client, override, tmp_path):
    def faux_embedder(textes: list[str]) -> np.ndarray:
        return np.ones((len(textes), 4), dtype=np.float32)

    override(get_embedder, faux_embedder)
    assert client.post("/assistant/reindex").status_code == 401
    assert client.post("/assistant/reindex", headers=_entetes()).status_code == 403

    reponse = client.post("/assistant/reindex", headers=_entetes(CLE_ADMIN))
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["passages"] > 0
    assert corps["index_semantique"] is True
    assert corps["morceaux_semantiques"] > 0
    assert corps["erreur"] is None
    assert (tmp_path / "index" / "vecteurs.npy").exists()
    assert (tmp_path / "index" / "morceaux.jsonl").exists()


def test_reindex_si_embedding_echoue_garde_le_lexical(client, override):
    def embedder_en_panne(textes: list[str]) -> np.ndarray:
        raise EmbeddingError("Ollama eteint")

    override(get_embedder, embedder_en_panne)
    reponse = client.post("/assistant/reindex", headers=_entetes(CLE_ADMIN))
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["index_semantique"] is False
    assert corps["passages"] > 0
    assert "Ollama eteint" in corps["erreur"]

    # L'assistant reste utilisable en recherche lexicale.
    suite = client.post(
        "/assistant",
        json={"question": "Comment verifier la dissipation thermique ?"},
        headers=_entetes(),
    )
    assert suite.status_code == 200
    assert suite.json()["sources"]


# ---------------------------------------------------------------------------
# Incident : message libre -> formulaire verifie par le LLM local
# ---------------------------------------------------------------------------


def test_incident_sans_cle_refuse(client):
    assert client.post("/incident", json={"message": "La presse 3 chauffe."}).status_code == 401


def test_incident_sans_llm_renvoie_503(client):
    reponse = client.post(
        "/incident", json={"message": "La presse 3 chauffe."}, headers=_entetes()
    )
    assert reponse.status_code == 503
    assert "LLM local" in reponse.json()["detail"]


def test_incident_avec_faux_llm(client, override):
    formulaire = {
        "machine": "Presse 3",
        "symptome": "surchauffe",
        "urgence": 2,
        "temperature_c": 85.0,
    }
    override(get_incident_llm, lambda consigne: json.dumps(formulaire))
    reponse = client.post(
        "/incident",
        json={"message": "La presse 3 chauffe, 85 °C."},
        headers=_entetes(),
    )
    assert reponse.status_code == 200
    assert reponse.json() == formulaire


def test_incident_reponse_invalide_renvoie_502(client, override):
    appels = 0

    def faux_llm(consigne: str) -> str:
        nonlocal appels
        appels += 1
        return "pas du json"

    override(get_incident_llm, faux_llm)
    reponse = client.post("/incident", json={"message": "message"}, headers=_entetes())
    assert reponse.status_code == 502
    assert appels == 2  # deux essais avant abandon


def test_incident_llm_en_panne_renvoie_502(client, override):
    from predimaint.llm import LLMError

    def en_panne(consigne: str) -> str:
        raise LLMError("connexion refusee")

    override(get_incident_llm, en_panne)
    reponse = client.post("/incident", json={"message": "message"}, headers=_entetes())
    assert reponse.status_code == 502
    assert "LLM local injoignable" in reponse.json()["detail"]

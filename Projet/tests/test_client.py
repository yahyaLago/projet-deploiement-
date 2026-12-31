"""Tests du client Python de l'API (TP3), hors ligne.

On remplace le reseau par un transport httpx simule : on verifie la methode,
le chemin, l'en-tete `X-API-Key`, le corps JSON et la traduction des erreurs.
"""

from __future__ import annotations

import json

import httpx
import pytest

from predimaint.client import PrediMaintClient, PrediMaintError

RELEVE = {
    "product_type": "M",
    "air_temperature_k": 298.1,
    "process_temperature_k": 308.6,
    "rotational_speed_rpm": 1551,
    "torque_nm": 42.8,
    "tool_wear_min": 0,
}


def _client(handler, **kwargs) -> PrediMaintClient:
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    return PrediMaintClient("http://api.test/", http_client=http, **kwargs)


def test_health_et_model_lisent_les_bons_endpoints():
    vus: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        vus.append(request.url.path)
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "model_loaded": True})
        return httpx.Response(200, json={"threshold": 0.31, "version": "0.2.0"})

    api = _client(handler)
    assert api.health()["status"] == "ok"
    assert api.model()["threshold"] == 0.31
    assert vus == ["/health", "/model"]


def test_predict_envoie_le_releve_avec_la_cle_technicien():
    vu: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        vu["methode"] = request.method
        vu["chemin"] = request.url.path
        vu["cle"] = request.headers.get("X-API-Key")
        vu["corps"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "prediction": 0,
                "failure_probability": 0.01,
                "threshold": 0.31,
                "alert_level": "low",
                "likely_mode": None,
                "top_factors": [],
                "model_version": "0.2.0",
            },
        )

    api = _client(handler, api_key="cle-tech", admin_key="cle-admin")
    resultat = api.predict(RELEVE)

    assert resultat["failure_probability"] == 0.01
    assert vu["methode"] == "POST"
    assert vu["chemin"] == "/predict"
    assert vu["cle"] == "cle-tech"
    assert vu["corps"] == RELEVE


def test_assistant_choisit_le_role_et_n_envoie_que_les_options_utiles():
    corps_vus: list[dict] = []
    cles_vues: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        corps_vus.append(json.loads(request.content))
        cles_vues.append(request.headers.get("X-API-Key"))
        return httpx.Response(
            200,
            json={
                "answer": "extrait",
                "sources": [],
                "mode": None,
                "generated": False,
                "refused": False,
                "role": "technicien",
                "retrieval": "tfidf",
            },
        )

    api = _client(handler, api_key="cle-tech", admin_key="cle-admin")
    api.assistant("Que faire en cas de surchauffe ?")
    api.assistant(
        "Combien coute un roulement 6205 ?",
        failure_mode="HDF",
        use_llm=False,
        admin=True,
    )

    assert corps_vus[0] == {"question": "Que faire en cas de surchauffe ?"}
    assert corps_vus[1] == {
        "question": "Combien coute un roulement 6205 ?",
        "failure_mode": "HDF",
        "use_llm": False,
    }
    assert cles_vues == ["cle-tech", "cle-admin"]


def test_incident_reindex_et_dataset_utilisent_les_bons_appels():
    vus: list[tuple[str, str, str | None, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        corps = json.loads(request.content) if request.content else None
        vus.append(
            (request.method, request.url.path, request.headers.get("X-API-Key"), corps)
        )
        if request.url.path == "/dataset/summary":
            return httpx.Response(200, json={"rows": 10, "failure_rate": 0.1})
        if request.url.path == "/incident":
            return httpx.Response(
                200,
                json={
                    "machine": "Presse 3",
                    "symptome": "surchauffe",
                    "urgence": 2,
                    "temperature_c": 85.0,
                },
            )
        return httpx.Response(200, json={"passages": 40, "index_semantique": False})

    api = _client(handler, api_key="cle-tech", admin_key="cle-admin")
    assert api.dataset_summary()["rows"] == 10
    assert api.incident("La presse 3 chauffe")["machine"] == "Presse 3"
    assert api.reindex()["passages"] == 40

    assert vus[0] == ("GET", "/dataset/summary", "cle-tech", None)
    assert vus[1] == ("POST", "/incident", "cle-tech", {"message": "La presse 3 chauffe"})
    assert vus[2] == ("POST", "/assistant/reindex", "cle-admin", None)


def test_drift_transmet_la_fenetre_last():
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200, json={"n_releves": 0, "suffisant": False})

    api = _client(handler, api_key="cle-tech")
    api.drift(last=100)
    api.drift()

    assert urls[0] == "http://api.test/drift?last=100"
    assert urls[1] == "http://api.test/drift"


def test_une_erreur_http_devient_une_predimaint_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"detail": "role admin requis"})

    api = _client(handler, api_key="cle-tech")
    with pytest.raises(PrediMaintError) as exc_info:
        api.reindex()

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "role admin requis"
    assert "403" in str(exc_info.value)


def test_une_erreur_sans_json_garde_le_texte():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="modele absent")

    api = _client(handler)
    with pytest.raises(PrediMaintError) as exc_info:
        api.model()

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "modele absent"


def test_une_erreur_de_validation_est_traduite_en_francais():
    """Un 422 Pydantic devient une phrase lisible, sans jargon ni JSON brut."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={
                "detail": [
                    {
                        "type": "less_than_equal",
                        "loc": ["body", "process_temperature_k"],
                        "msg": "Input should be less than or equal to 400",
                        "input": 1000,
                        "ctx": {"le": 400},
                    }
                ]
            },
        )

    api = _client(handler, api_key="cle-tech")
    with pytest.raises(PrediMaintError) as exc_info:
        api.predict(RELEVE)

    detail = exc_info.value.detail
    assert "Température du process" in detail
    assert "1000 K" in detail
    assert "400 K" in detail
    assert "250 à 400 K" in detail
    assert "less_than_equal" not in detail
    assert "loc" not in detail


def test_me_lit_le_role_avec_la_cle_du_client():
    vus: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        vus.append(request.headers.get("X-API-Key"))
        return httpx.Response(200, json={"nom": "admin", "role": "admin"})

    api = _client(handler, api_key="cle-admin")
    assert api.me() == {"nom": "admin", "role": "admin"}
    assert vus == ["cle-admin"]


def test_api_injoignable_est_signalee_avec_le_code_zero():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connexion refusee", request=request)

    api = _client(handler)
    with pytest.raises(PrediMaintError) as exc_info:
        api.health()

    assert exc_info.value.status_code == 0
    assert "API injoignable" in exc_info.value.detail


def test_une_reponse_non_json_est_signalee():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>pas du json</html>")

    api = _client(handler)
    with pytest.raises(PrediMaintError) as exc_info:
        api.health()

    assert "Reponse non JSON" in exc_info.value.detail

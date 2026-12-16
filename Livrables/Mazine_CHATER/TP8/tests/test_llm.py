"""Tests du sprint 1 : formulaire Incident et extraction par un (faux) LLM.

Aucun test n'appelle Ollama : le LLM est une fonction passée en paramètre,
remplacée ici par des réponses choisies. Les tests tournent donc hors ligne
et dans la CI de GitHub, où aucun serveur Ollama n'est installé.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

import maintai.llm as module_llm
from maintai.config import get_settings
from maintai.llm import (
    Incident,
    consigne_incident,
    extraire_incident,
    ollama,
    ollama_incident,
)


def faux_llm(reponses: list[str]):
    """Rend les réponses dans l'ordre et garde les consignes reçues."""
    consignes: list[str] = []

    def appeler(consigne: str) -> str:
        consignes.append(consigne)
        return reponses[len(consignes) - 1]

    return appeler, consignes


def test_un_incident_valide_est_lu_directement():
    llm, consignes = faux_llm(
        ['{"machine": "presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85}']
    )
    incident = extraire_incident("la presse 3 chauffe et vibre", llm)
    assert incident.machine == "presse 3"
    assert incident.symptome == "vibration"
    assert incident.urgence == 3
    assert incident.temperature_c == 85.0
    assert len(consignes) == 1
    assert "la presse 3 chauffe et vibre" in consignes[0]


def test_la_temperature_est_optionnelle():
    llm, _ = faux_llm(['{"machine": "C1", "symptome": "bruit", "urgence": 1}'])
    incident = extraire_incident("le compresseur fait du bruit", llm)
    assert incident.temperature_c is None


def test_une_reponse_invalide_est_renvoyee_une_fois_avec_l_erreur():
    llm, consignes = faux_llm(
        [
            '{"machine": "presse 3", "symptome": "chaleur", "urgence": 9}',
            '{"machine": "presse 3", "symptome": "surchauffe", "urgence": 2, "temperature_c": 85}',
        ]
    )
    incident = extraire_incident("la presse 3 chauffe", llm)
    assert incident.symptome == "surchauffe"
    assert incident.urgence == 2
    assert len(consignes) == 2
    assert "Réponse invalide" in consignes[1]
    assert "Corrige-la" in consignes[1]


def test_deux_reponses_invalides_abandonnent_apres_deux_essais():
    llm, consignes = faux_llm(["pas du json", "toujours pas du json"])
    with pytest.raises(ValueError, match="deux essais"):
        extraire_incident("message", llm)
    assert len(consignes) == 2


def test_un_symptome_hors_liste_est_refuse():
    with pytest.raises(ValidationError):
        Incident.model_validate(
            {"machine": "presse 3", "symptome": "chaleur", "urgence": 2, "temperature_c": 85}
        )


def test_l_urgence_doit_etre_entre_1_et_3():
    with pytest.raises(ValidationError):
        Incident.model_validate({"machine": "presse 3", "symptome": "autre", "urgence": 4})
    with pytest.raises(ValidationError):
        Incident.model_validate({"machine": "presse 3", "symptome": "autre", "urgence": 0})


def test_un_json_encadre_de_balises_est_refuse_par_pydantic():
    # Le petit modèle sans schéma encadre souvent sa réponse : Pydantic est strict.
    llm, _ = faux_llm(
        [
            '```json\n{"machine": "presse 3", "symptome": "vibration", "urgence": 3}\n```',
            '```json\n{"machine": "presse 3", "symptome": "vibration", "urgence": 3}\n```',
        ]
    )
    with pytest.raises(ValueError, match="deux essais"):
        extraire_incident("la presse vibre", llm)


def test_consigne_incident_contient_le_message_et_les_champs():
    consigne = consigne_incident("la presse vibre")
    assert "la presse vibre" in consigne
    assert "machine" in consigne
    assert "symptome" in consigne
    assert "urgence" in consigne
    assert "temperature_c" in consigne


class FausseReponse:
    """Imite la réponse httpx d'Ollama."""

    def __init__(self, contenu: str = '{"machine": "C1", "symptome": "autre", "urgence": 1}'):
        self.contenu = contenu

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {"message": {"content": self.contenu}}


def test_ollama_envoye_la_consigne_et_le_schema(monkeypatch):
    appels: list[tuple[str, dict]] = []

    def faux_post(url: str, json: dict, timeout: int) -> FausseReponse:
        appels.append((url, json))
        return FausseReponse()

    monkeypatch.setenv("MAINTAI_LLM_URL", "http://localhost:11434/")
    monkeypatch.setenv("MAINTAI_LLM_MODEL", "modele-test")
    monkeypatch.setattr(module_llm.httpx, "post", faux_post)

    texte = ollama("bonjour", schema=Incident.model_json_schema())

    assert texte == '{"machine": "C1", "symptome": "autre", "urgence": 1}'
    assert len(appels) == 1
    url, corps = appels[0]
    assert url == "http://localhost:11434/api/chat"
    assert corps["model"] == "modele-test"
    assert corps["stream"] is False
    assert corps["options"] == {"temperature": 0}
    assert corps["messages"][0]["content"] == "bonjour"
    assert corps["format"]["title"] == "Incident"


def test_ollama_sans_schema_n_envoie_pas_de_format(monkeypatch):
    appels: list[dict] = []

    def faux_post(url: str, json: dict, timeout: int) -> FausseReponse:
        appels.append(json)
        return FausseReponse("du texte libre")

    monkeypatch.setattr(module_llm.httpx, "post", faux_post)
    assert ollama("bonjour") == "du texte libre"
    assert "format" not in appels[0]


def test_ollama_incident_impose_le_schema_incident(monkeypatch):
    recu: list[dict | None] = []

    def faux_ollama(consigne: str, schema: dict | None = None) -> str:
        recu.append(schema)
        return '{"machine": "C1", "symptome": "autre", "urgence": 1}'

    monkeypatch.setattr(module_llm, "ollama", faux_ollama)
    ollama_incident("message")
    assert recu == [Incident.model_json_schema()]


def test_main_sans_argument_affiche_l_usage(capsys):
    assert module_llm.main([]) == 2
    assert "Usage" in capsys.readouterr().out


def test_main_avec_message_affiche_le_json(monkeypatch, capsys):
    monkeypatch.setattr(
        module_llm,
        "ollama_incident",
        lambda consigne: '{"machine": "presse 3", "symptome": "vibration", "urgence": 3}',
    )
    assert module_llm.main(["la presse", "vibre"]) == 0
    sortie = json.loads(capsys.readouterr().out)
    assert sortie == {
        "machine": "presse 3",
        "symptome": "vibration",
        "urgence": 3,
        "temperature_c": None,
    }


def test_get_settings_relit_l_environnement(monkeypatch, tmp_path):
    monkeypatch.setenv("MAINTAI_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setenv("MAINTAI_LLM_MODEL", "mon-modele")
    settings = get_settings()
    assert settings.index_dir == tmp_path / "index"
    assert settings.llm_model == "mon-modele"
    assert settings.corpus_dir.name == "corpus"
    assert settings.eval_dir.name == "rag_eval"

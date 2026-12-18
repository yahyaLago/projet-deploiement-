"""Tests du LLM local : extraction d'incident verifiee, essais et erreurs.

Le vrai Ollama n'est jamais appele : un faux LLM est injecte.
"""

from __future__ import annotations

import json

import pytest

from predimaint import llm as module_llm
from predimaint.llm import Incident, LLMError, extraire_incident, main

INCIDENT_VALIDE = {
    "machine": "Presse 3",
    "symptome": "surchauffe",
    "urgence": 2,
    "temperature_c": 85.0,
}


def test_extraction_nominale_remplit_le_formulaire():
    appels: list[str] = []

    def faux_llm(consigne: str) -> str:
        appels.append(consigne)
        return json.dumps(INCIDENT_VALIDE)

    incident = extraire_incident("La presse 3 chauffe, 85 °C.", faux_llm)
    assert isinstance(incident, Incident)
    assert incident.machine == "Presse 3"
    assert incident.symptome == "surchauffe"
    assert incident.urgence == 2
    assert incident.temperature_c == 85.0
    assert len(appels) == 1
    assert "presse 3 chauffe" in appels[0].lower()


def test_extraction_sans_temperature_accepte_null():
    donnees = dict(INCIDENT_VALIDE, temperature_c=None)
    incident = extraire_incident("message", lambda consigne: json.dumps(donnees))
    assert incident.temperature_c is None


def test_extraction_reessaie_une_fois_apres_reponse_invalide():
    reponses = iter(["pas du json", json.dumps(INCIDENT_VALIDE)])
    consignes: list[str] = []

    def faux_llm(consigne: str) -> str:
        consignes.append(consigne)
        return next(reponses)

    incident = extraire_incident("message", faux_llm)
    assert incident.machine == "Presse 3"
    assert len(consignes) == 2
    # Le second essai rappelle l'erreur au modele.
    assert "Reponse invalide" in consignes[1]
    assert "Corrige" in consignes[1]


def test_extraction_rejette_une_valeur_hors_schema_et_abandonne():
    mauvais = dict(INCIDENT_VALIDE, symptome="explosion", urgence=9)
    appels = 0

    def faux_llm(consigne: str) -> str:
        nonlocal appels
        appels += 1
        return json.dumps(mauvais)

    with pytest.raises(ValueError, match="JSON valide"):
        extraire_incident("message", faux_llm)
    assert appels == 2  # au plus deux essais


def test_incident_refuse_une_urgence_hors_bornes():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Incident(machine="M1", symptome="bruit", urgence=4)


def test_une_erreur_ollama_remonte_telle_quelle():
    def faux_llm(consigne: str) -> str:
        raise LLMError("Ollama est eteint")

    with pytest.raises(LLMError):
        extraire_incident("message", faux_llm)


def test_cli_sans_argument_affiche_l_usage(capsys):
    assert main([]) == 2
    assert "Usage" in capsys.readouterr().out


def test_cli_affiche_le_json_et_renvoie_0(monkeypatch, capsys):
    monkeypatch.setattr(
        module_llm, "ollama_incident", lambda consigne: json.dumps(INCIDENT_VALIDE)
    )
    assert main(["La presse 3 chauffe"]) == 0
    sortie = json.loads(capsys.readouterr().out)
    assert sortie["symptome"] == "surchauffe"
    assert sortie["machine"] == "Presse 3"


def test_cli_llm_indisponible_renvoie_1(monkeypatch, capsys):
    def en_panne(consigne: str) -> str:
        raise LLMError("connexion refusee")

    monkeypatch.setattr(module_llm, "ollama_incident", en_panne)
    assert main(["message"]) == 1
    assert "LLM local indisponible" in capsys.readouterr().err


def test_cli_reponse_invalide_renvoie_1(monkeypatch, capsys):
    monkeypatch.setattr(module_llm, "ollama_incident", lambda consigne: "n'importe quoi")
    assert main(["message"]) == 1
    assert "Extraction impossible" in capsys.readouterr().err

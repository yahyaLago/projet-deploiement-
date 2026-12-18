"""LLM local (Ollama) : extraction d'incident et redaction de reponse sourcee.

Aucun appel a un service externe : Ollama tourne sur le poste ou sur le reseau
interne (`PREDIMAINT_LLM_URL`). Le modele est `qwen2.5:1.5b` par defaut, avec
un formulaire JSON impose (schema Pydantic) pour que la reponse soit
verifiable. Le timeout est de 300 s : sur un PC sans carte graphique, le
premier appel charge le modele (mesure > 120 s au TP8).

Usage :
    python -m predimaint.llm "la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin"
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .config import get_settings
from .schemas import GeneratedAnswer

# Un LLM, pour le reste du code : une fonction qui recoit un texte et rend un texte.
LLM = Callable[[str], str]

# Timeout large : le premier chargement du modele sur CPU prend plus de 2 minutes.
TIMEOUT_OLLAMA = 300.0


class LLMError(RuntimeError):
    """Ollama est injoignable ou a renvoye une reponse inexploitable."""


class Incident(BaseModel):
    """Le formulaire que le LLM doit remplir a partir d'un message libre."""

    machine: str = Field(min_length=1, max_length=80)
    symptome: Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
    urgence: int = Field(ge=1, le=3, description="1 faible, 2 a traiter, 3 arret immediat.")
    temperature_c: float | None = Field(
        default=None, ge=-20, le=150, description="Si le message la donne."
    )


def ollama(consigne: str, schema: dict | None = None) -> str:
    """Envoie la consigne au serveur Ollama et rend le texte de sa reponse."""
    settings = get_settings()
    corps: dict = {
        "model": settings.llm_model,
        "stream": False,  # la reponse entiere, d'un coup
        "options": {"temperature": 0},  # extraction : meme reponse au meme message
        "messages": [{"role": "user", "content": consigne}],
    }
    if schema is not None:
        corps["format"] = schema  # le modele ne peut ecrire que du JSON conforme au schema

    try:
        reponse = httpx.post(
            f"{settings.llm_url.rstrip('/')}/api/chat",
            json=corps,
            timeout=TIMEOUT_OLLAMA,
        )
        reponse.raise_for_status()
        contenu = reponse.json()["message"]["content"]
    except (httpx.HTTPError, KeyError, ValueError) as err:
        raise LLMError(f"Ollama n'a pas repondu correctement : {err}") from err
    return str(contenu)


def ollama_incident(consigne: str) -> str:
    """L'appel reel utilise en service : Ollama, avec le formulaire Incident impose."""
    return ollama(consigne, schema=Incident.model_json_schema())


def ollama_answer(consigne: str) -> str:
    """L'appel reel utilise en service : Ollama, avec le formulaire de reponse sourcee."""
    return ollama(consigne, schema=GeneratedAnswer.model_json_schema())


def extraire_incident(message: str, llm: LLM) -> Incident:
    """Demande au LLM de remplir le formulaire ; verifie ; reessaie une fois ; abandonne."""
    consigne = (
        "Extrais l'incident de ce message de technicien. Reponds uniquement en JSON "
        "avec les champs machine, symptome (surchauffe, vibration, bruit, fuite, arret, "
        "autre), urgence (1 a 3), temperature_c (nombre ou null).\n\n"
        f"{message}"
    )
    derniere_erreur = ""
    for _ in range(2):  # au plus deux essais
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)  # lit ET verifie
        except ValidationError as err:
            derniere_erreur = str(err.errors()[0]["msg"]) if err.errors() else str(err)
            consigne += (
                f"\n\nReponse invalide : {derniere_erreur}. "
                "Corrige-la et reponds uniquement avec le JSON."
            )
    raise ValueError(f"Le LLM n'a pas produit de JSON valide ({derniere_erreur})")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print('Usage : python -m predimaint.llm "message du technicien"')
        return 2
    try:
        incident = extraire_incident(" ".join(argv), ollama_incident)
    except LLMError as err:
        print(f"LLM local indisponible : {err}", file=sys.stderr)
        return 1
    except ValueError as err:
        print(f"Extraction impossible : {err}", file=sys.stderr)
        return 1
    print(json.dumps(incident.model_dump(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

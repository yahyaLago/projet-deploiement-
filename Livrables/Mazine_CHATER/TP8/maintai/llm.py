"""Un modèle de langage derrière une simple fonction : du message au incident vérifié.

Le LLM est appelé par HTTP sur le serveur Ollama local. Le reste du code ne
connaît que le type `LLM` (une fonction texte -> texte), ce qui permet de le
remplacer par un faux LLM dans les tests, sans Ollama et sans réseau.

Usage :
    python -m maintai.llm "la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin"
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from maintai.config import get_settings

# Un LLM, pour le reste du code : une fonction qui reçoit un texte et rend un texte.
LLM = Callable[[str], str]


class Incident(BaseModel):
    """Le formulaire que le LLM doit remplir. Pydantic vérifie la forme, pas la vérité."""

    machine: str
    symptome: Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
    urgence: int = Field(ge=1, le=3)
    temperature_c: float | None = Field(default=None, ge=-20, le=150)


def ollama(consigne: str, schema: dict | None = None) -> str:
    """Envoie la consigne au serveur Ollama et rend le texte de sa réponse.

    `temperature=0` rend l'extraction reproductible. Si `schema` est fourni,
    Ollama impose que la réponse respecte ce schéma JSON : c'est la différence
    entre « demander gentiment » et « garantir la forme ».
    """
    settings = get_settings()
    corps: dict = {
        "model": settings.llm_model,
        "stream": False,
        "options": {"temperature": 0},
        "messages": [{"role": "user", "content": consigne}],
    }
    if schema is not None:
        corps["format"] = schema
    # 300 s : sur un PC sans carte graphique, le premier appel charge le modèle (~2 min).
    reponse = httpx.post(f"{settings.llm_url}/api/chat", json=corps, timeout=300)
    reponse.raise_for_status()
    return reponse.json()["message"]["content"]


def ollama_incident(consigne: str) -> str:
    """L'appel réel utilisé en service : Ollama, avec le formulaire Incident imposé."""
    return ollama(consigne, schema=Incident.model_json_schema())


def consigne_incident(message: str) -> str:
    """La consigne envoyée au LLM pour extraire un incident d'un message."""
    return (
        "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
        f"avec les champs machine, symptome, urgence (1 à 3), temperature_c.\n\n{message}"
    )


def extraire_incident(message: str, llm: LLM) -> Incident:
    """Demande au LLM de remplir le formulaire ; vérifie ; renvoie l'erreur une fois.

    Au plus deux essais : si la deuxième réponse est encore invalide, on
    abandonne avec une erreur claire plutôt que de boucler indéfiniment.
    """
    consigne = consigne_incident(message)
    for _ in range(2):
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)
        except ValidationError as err:
            premier = err.errors()[0]
            consigne += (
                f"\n\nRéponse invalide : {premier['msg']}. "
                "Corrige-la et réponds uniquement avec le JSON."
            )
    raise ValueError("Le LLM n'a pas produit de JSON valide après deux essais")


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée : python -m maintai.llm "message du technicien"."""
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print('Usage : python -m maintai.llm "message du technicien"')
        return 2
    incident = extraire_incident(" ".join(argv), ollama_incident)
    print(json.dumps(incident.model_dump(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

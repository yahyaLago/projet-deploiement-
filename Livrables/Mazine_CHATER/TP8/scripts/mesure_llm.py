"""Mesure du sprint 1 : combien de réponses valides avec et sans schéma imposé.

Pour chaque message de messages.txt, on appelle le vrai modèle Ollama deux fois :
1. sans `format` (on demande simplement du JSON dans la consigne) ;
2. avec le schéma `Incident` imposé par Ollama (`ollama_incident`).

On valide chaque réponse avec Pydantic et on écrit le résultat dans
reports/sprint1.json. Usage (depuis TP8) :
    python -m scripts.mesure_llm
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
from pydantic import ValidationError

from maintai.llm import Incident, consigne_incident, ollama, ollama_incident

ROOT = Path(__file__).resolve().parent.parent


def essai(message: str, avec_schema: bool) -> dict:
    """Un appel au LLM, chronométré, puis validé par Pydantic."""
    consigne = consigne_incident(message)
    debut = time.perf_counter()
    try:
        brut = ollama_incident(consigne) if avec_schema else ollama(consigne)
    except (httpx.HTTPError, KeyError) as err:  # réseau ou serveur : on le note
        return {"valide": False, "erreur": f"appel : {err}", "brut": "", "secondes": None}
    secondes = round(time.perf_counter() - debut, 1)
    try:
        incident = Incident.model_validate_json(brut)
    except ValidationError as err:
        return {
            "valide": False,
            "erreur": err.errors()[0]["msg"],
            "brut": brut,
            "secondes": secondes,
        }
    return {
        "valide": True,
        "incident": incident.model_dump(),
        "brut": brut,
        "secondes": secondes,
    }


def main() -> int:
    chemin = ROOT / "messages.txt"
    messages = [ligne.strip() for ligne in chemin.read_text(encoding="utf-8").splitlines()]
    messages = [message for message in messages if message]

    resultats = []
    for message in messages:
        sans = essai(message, avec_schema=False)
        avec = essai(message, avec_schema=True)
        resultats.append({"message": message, "sans_schema": sans, "avec_schema": avec})
        print(f"Message : {message}")
        print(f"  sans schéma : valide={sans['valide']} ({sans['secondes']} s) {sans['brut'][:90]!r}")
        print(f"  avec schéma : valide={avec['valide']} ({avec['secondes']} s) {avec['brut'][:90]!r}")

    total = len(resultats)
    valides_sans = sum(1 for r in resultats if r["sans_schema"]["valide"])
    valides_avec = sum(1 for r in resultats if r["avec_schema"]["valide"])
    temps_avec = [r["avec_schema"]["secondes"] for r in resultats if r["avec_schema"]["secondes"]]
    print(f"\nSans schéma : {valides_sans}/{total} réponses valides")
    print(f"Avec schéma : {valides_avec}/{total} réponses valides")
    if temps_avec:
        print(f"Temps avec schéma : {min(temps_avec)} s à {max(temps_avec)} s")

    rapport = {
        "total": total,
        "valides_sans_schema": valides_sans,
        "valides_avec_schema": valides_avec,
        "resultats": resultats,
    }
    dossier = ROOT / "reports"
    dossier.mkdir(exist_ok=True)
    (dossier / "sprint1.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Rapport écrit : {dossier / 'sprint1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

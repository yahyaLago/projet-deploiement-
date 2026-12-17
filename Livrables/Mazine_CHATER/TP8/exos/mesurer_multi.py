"""Exercice 4 du TP8 : symptomes en liste, avec et sans limite de longueur (Ollama réel).

Usage : python exos/mesurer_multi.py
Écrit reports/sprint1_multi.json.

Mesure complémentaire : sans max_length, le petit modèle part en boucle sur le
premier message (appel non-stream mesuré en timeout à 300 s). Pour garder la
mesure des 5 messages raisonnable, le mode sans limite lit la réponse en flux
et s'arrête au bout de 5 s (ou à la fin si elle arrive avant).
"""
import json
import sys
import time
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from maintai.config import get_settings
from maintai.llm import ollama

MESSAGES = [ligne.strip() for ligne in (ROOT / "messages.txt").read_text(encoding="utf-8").splitlines()
            if ligne.strip()]
SYMPTOMES = Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
CONSIGNE = (
    "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
    "avec les champs machine, symptomes (liste), urgence (1 à 3), temperature_c.\n\n{message}"
)


class IncidentSansLimite(BaseModel):
    machine: str
    symptomes: list[SYMPTOMES] = Field(min_length=1)
    urgence: int = Field(ge=1, le=3)
    temperature_c: float | None = Field(default=None, ge=-20, le=150)


class IncidentBorne(BaseModel):
    machine: str
    symptomes: list[SYMPTOMES] = Field(min_length=1, max_length=3)
    urgence: int = Field(ge=1, le=3)
    temperature_c: float | None = Field(default=None, ge=-20, le=150)


def flux_borne(message: str, modele, limite_s: float = 5.0) -> dict:
    """Lit le flux du modèle pendant au plus `limite_s` secondes et compte ce qu'il produit."""
    s = get_settings()
    corps = {
        "model": s.llm_model,
        "stream": True,
        "options": {"temperature": 0},
        "messages": [{"role": "user", "content": CONSIGNE.format(message=message)}],
        "format": modele.model_json_schema(),
    }
    debut = time.perf_counter()
    texte = ""
    termine = False
    try:
        with httpx.stream("POST", f"{s.llm_url}/api/chat", json=corps,
                          timeout=httpx.Timeout(limite_s, read=limite_s)) as r:
            for ligne in r.iter_lines():
                if not ligne.strip():
                    continue
                donnees = json.loads(ligne)
                texte += donnees.get("message", {}).get("content", "")
                if donnees.get("done"):
                    termine = True
                    break
                if time.perf_counter() - debut >= limite_s:
                    break
    except httpx.HTTPError as err:
        return {"termine": False, "erreur": f"{type(err).__name__}: {err}", "secondes": limite_s}
    return {
        "termine": termine,
        "secondes": round(time.perf_counter() - debut, 1),
        "caracteres": len(texte),
        "occurrences_fuite": texte.count('"fuite"'),
        "debut": texte[:220],
    }


def extraire_borne(message: str, modele) -> dict:
    consigne = CONSIGNE.format(message=message)
    debut = time.perf_counter()
    bruts = []
    for _ in range(2):
        brut = ollama(consigne, schema=modele.model_json_schema())
        bruts.append(brut)
        try:
            incident = modele.model_validate_json(brut)
            return {
                "valide": True,
                "sortie": incident.model_dump(),
                "secondes": round(time.perf_counter() - debut, 1),
            }
        except ValidationError as err:
            consigne += (
                f"\n\nRéponse invalide : {err.errors()[0]['msg']}. "
                "Corrige-la et réponds uniquement avec le JSON."
            )
    return {"valide": False, "bruts": bruts, "secondes": round(time.perf_counter() - debut, 1)}


def main() -> int:
    resultats = {
        "schema_sans_limite": IncidentSansLimite.model_json_schema()["properties"]["symptomes"],
        "schema_borne": IncidentBorne.model_json_schema()["properties"]["symptomes"],
        "sans_limite_flux_5s": [],
        "avec_max_length_3": [],
    }
    print("=== min_length=1 seul (flux arrêté après 5 s) ===", flush=True)
    for message in MESSAGES:
        r = flux_borne(message, IncidentSansLimite)
        r["message"] = message
        resultats["sans_limite_flux_5s"].append(r)
        print(f"{r['secondes']:4.1f} s  termine={r.get('termine')}  "
              f"caracteres={r.get('caracteres')}  fuite={r.get('occurrences_fuite')}", flush=True)

    print("=== max_length=3 ===", flush=True)
    for message in MESSAGES:
        r = extraire_borne(message, IncidentBorne)
        r["message"] = message
        resultats["avec_max_length_3"].append(r)
        print(f"{r['secondes']:4.1f} s  {json.dumps(r.get('sortie'), ensure_ascii=False)}", flush=True)

    dossier = ROOT / "reports"
    dossier.mkdir(exist_ok=True)
    (dossier / "sprint1_multi.json").write_text(
        json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Résultats écrits dans reports/sprint1_multi.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

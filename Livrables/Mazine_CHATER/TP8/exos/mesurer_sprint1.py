"""Exercices 1 à 4 du TP8 : mesurer le LLM réel (Ollama, qwen2.5:1.5b).

Usage : python exos/mesurer_sprint1.py
Écrit reports/sprint1_exercices.json et affiche un résumé lisible.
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

from exos.outils import nettoyer
from maintai.config import get_settings
from maintai.llm import Incident, extraire_incident, ollama, ollama_incident

MESSAGES = [ligne.strip() for ligne in (ROOT / "messages.txt").read_text(encoding="utf-8").splitlines()
            if ligne.strip()]

CONSIGNE = (
    "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
    "avec les champs machine, symptome, urgence (1 à 3), temperature_c.\n\n{message}"
)

SYMPTOMES = Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]


def incident_multi(max_length: int | None):
    """Variante de l'exercice 4 : symptomes est une liste, bornée ou non."""
    if max_length is None:
        class IncidentMulti(BaseModel):
            machine: str
            symptomes: list[SYMPTOMES] = Field(min_length=1)
            urgence: int = Field(ge=1, le=3)
            temperature_c: float | None = Field(default=None, ge=-20, le=150)
    else:
        class IncidentMulti(BaseModel):
            machine: str
            symptomes: list[SYMPTOMES] = Field(min_length=1, max_length=max_length)
            urgence: int = Field(ge=1, le=3)
            temperature_c: float | None = Field(default=None, ge=-20, le=150)
    return IncidentMulti


def extraire_multi(message: str, modele) -> tuple[object | None, list[str], float]:
    """Même principe que extraire_incident (deux essais), avec le schéma multi-symptômes."""
    consigne = (
        "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
        "avec les champs machine, symptomes (liste), urgence (1 à 3), temperature_c.\n\n"
        f"{message}"
    )
    debut = time.perf_counter()
    bruts = []
    for _ in range(2):
        brut = ollama(consigne, schema=modele.model_json_schema())
        bruts.append(brut)
        try:
            return modele.model_validate_json(brut), bruts, time.perf_counter() - debut
        except ValidationError as err:
            consigne += (
                f"\n\nRéponse invalide : {err.errors()[0]['msg']}. "
                "Corrige-la et réponds uniquement avec le JSON."
            )
    return None, bruts, time.perf_counter() - debut


def poster_temperature(consigne: str, temperature: float) -> tuple[str, float]:
    """Appel direct à /api/chat avec le schéma Incident et la température demandée."""
    s = get_settings()
    corps = {
        "model": s.llm_model,
        "stream": False,
        "options": {"temperature": temperature},
        "messages": [{"role": "user", "content": consigne}],
        "format": Incident.model_json_schema(),
    }
    debut = time.perf_counter()
    r = httpx.post(f"{s.llm_url}/api/chat", json=corps, timeout=300)
    r.raise_for_status()
    return r.json()["message"]["content"], time.perf_counter() - debut


def main() -> int:
    resultats: dict = {"messages": MESSAGES}

    # Exercice 1 : avec schéma
    print("=== Exercice 1 : les 5 messages avec schéma ===", flush=True)
    schema = []
    for message in MESSAGES:
        debut = time.perf_counter()
        try:
            incident = extraire_incident(message, ollama_incident)
            sortie = incident.model_dump()
            valide = True
        except ValueError as err:
            sortie = str(err)
            valide = False
        duree = time.perf_counter() - debut
        schema.append({"message": message, "valide": valide, "sortie": sortie, "secondes": round(duree, 1)})
        print(f"{duree:5.1f} s  {json.dumps(sortie, ensure_ascii=False)}", flush=True)
    resultats["avec_schema"] = schema

    # Exercice 2 : sans schéma, réponse brute puis nettoyée
    print("\n=== Exercice 2 : les 5 messages sans schéma ===", flush=True)
    sans_schema = []
    for message in MESSAGES:
        consigne = CONSIGNE.format(message=message)
        debut = time.perf_counter()
        brut = ollama(consigne)                    # aucun format imposé
        duree = time.perf_counter() - debut
        propre = nettoyer(brut)
        try:
            incident = Incident.model_validate_json(propre)
            valide_apres_nettoyage = True
            sortie = incident.model_dump()
        except ValidationError:
            valide_apres_nettoyage = False
            sortie = None
        sans_schema.append({
            "message": message,
            "brut": brut,
            "nettoye": propre,
            "valide_apres_nettoyage": valide_apres_nettoyage,
            "sortie": sortie,
            "secondes": round(duree, 1),
        })
        print(f"{duree:5.1f} s  brut={brut!r}  valide_apres_nettoyage={valide_apres_nettoyage}", flush=True)
    resultats["sans_schema"] = sans_schema

    # Exercice 2 : un appel réel à extraire_incident sans schéma (deux essais)
    print("\n=== Exercice 2 : extraire_incident sans schéma, premier message ===", flush=True)
    debut = time.perf_counter()
    try:
        inc = extraire_incident(MESSAGES[0], ollama)
        issue = {"valide": True, "sortie": inc.model_dump()}
    except ValueError as err:
        issue = {"valide": False, "erreur": str(err)}
    issue["secondes"] = round(time.perf_counter() - debut, 1)
    print(issue, flush=True)
    resultats["extraire_sans_schema_premier_message"] = issue

    # Exercice 3 : température 0 puis 1, premier message, 5 fois
    print("\n=== Exercice 3 : température 0 puis 1 (5 appels chacun) ===", flush=True)
    premier = MESSAGES[0]
    temperatures = {}
    for temperature in (0, 1):
        essais = []
        for _ in range(5):
            brut, duree = poster_temperature(CONSIGNE.format(message=premier), float(temperature))
            essais.append({"brut": brut, "secondes": round(duree, 1)})
            print(f"T={temperature} {duree:5.1f} s  {brut}", flush=True)
        uniques = sorted({e["brut"] for e in essais})
        temperatures[str(temperature)] = {
            "essais": essais,
            "distinctes": len(uniques),
            "reponses": uniques,
        }
    resultats["temperature"] = temperatures

    # Exercice 4 : plusieurs symptômes, min_length=1 seul puis max_length=3
    print("\n=== Exercice 4 : symptomes en liste ===", flush=True)
    multi = {}
    for etiquette, max_length in (("min_length_1", None), ("max_length_3", 3)):
        modele = incident_multi(max_length)
        schema_envoye = modele.model_json_schema()
        essais = []
        print(f"--- {etiquette} ---", flush=True)
        for message in MESSAGES:
            incident, bruts, duree = extraire_multi(message, modele)
            essais.append({
                "message": message,
                "valide": incident is not None,
                "sortie": incident.model_dump() if incident is not None else None,
                "bruts": bruts,
                "secondes": round(duree, 1),
            })
            print(f"{duree:5.1f} s  {incident.model_dump() if incident is not None else 'INVALIDE'}",
                  flush=True)
        multi[etiquette] = {
            "schema_symptomes": schema_envoye["properties"]["symptomes"],
            "essais": essais,
        }
    resultats["multi_symptomes"] = multi

    dossier = ROOT / "reports"
    dossier.mkdir(exist_ok=True)
    (dossier / "sprint1_exercices.json").write_text(
        json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nRésultats écrits dans reports/sprint1_exercices.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

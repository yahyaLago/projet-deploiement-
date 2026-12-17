"""Vérifie les codes HTTP réels de l'API TP9 (uvicorn lancé sur le port 8010 avec .env).

Usage : les clés sont lues dans les variables MAINTAI_API_KEY et MAINTAI_ADMIN_KEY
(les mêmes valeurs que dans votre .env local, jamais écrites dans ce fichier).
"""
import json
import os
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
URL = "http://127.0.0.1:8010"
TECH = {"X-API-Key": os.environ["MAINTAI_API_KEY"]}
ADMIN = {"X-API-Key": os.environ["MAINTAI_ADMIN_KEY"]}

for _ in range(60):
    try:
        if httpx.get(f"{URL}/health", timeout=2).status_code == 200:
            break
    except httpx.HTTPError:
        time.sleep(0.5)
else:
    raise SystemExit("API injoignable sur le port 8010")

res = {}


def appel(nom: str, methode: str, chemin: str, **kwargs) -> None:
    debut = time.perf_counter()
    r = httpx.request(methode, f"{URL}{chemin}", timeout=300, **kwargs)
    duree = time.perf_counter() - debut
    try:
        corps = r.json()
    except ValueError:
        corps = r.text[:300]
    res[nom] = {"code": r.status_code, "secondes": round(duree, 1), "corps": corps}
    print(f"{nom}: {r.status_code} ({duree:.1f} s) {json.dumps(corps, ensure_ascii=False)[:240]}", flush=True)


appel("question_sans_cle", "POST", "/v1/question", json={"question": "Que faire si la vibration dépasse 15 mm/s ?"})
appel("question_600_caracteres_technicien", "POST", "/v1/question",
      json={"question": "x" * 600}, headers=TECH)
appel("reindex_technicien", "POST", "/v1/reindex", headers=TECH)
appel("reindex_admin", "POST", "/v1/reindex", headers=ADMIN)
appel("question_technicien_vibration", "POST", "/v1/question",
      json={"question": "Que faire si la vibration dépasse 15 mm/s ?"}, headers=TECH)
appel("question_technicien_prix", "POST", "/v1/question",
      json={"question": "Combien coûte un roulement 6205 ?"}, headers=TECH)
appel("question_admin_prix", "POST", "/v1/question",
      json={"question": "Combien coûte un roulement 6205 ?"}, headers=ADMIN)
appel("question_sans_index_503", "POST", "/v1/question",
      json={"question": "Que faire si la vibration dépasse 15 mm/s ?"}, headers=TECH)  # après reindex, index présent
(ROOT / "reports" / "codes_http_tp9.json").write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

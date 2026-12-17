"""Exercice 8 du TP8 : Ollama comme serveur pour plusieurs élèves (mesuré sur un seul PC).

Usage : python exos/mesurer_serveur.py
Écrit reports/serveur_exercice.json.

- vérifie l'adresse d'écoute d'Ollama (127.0.0.1 seulement ici) ;
- mesure 5 messages pour un élève, puis 3 élèves en même temps (même PC, localhost) ;
- essaie l'adresse réseau du PC pour montrer que Ollama n'y répond pas sans OLLAMA_HOST=0.0.0.0.
"""
import json
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
MESSAGES = [ligne.strip() for ligne in (ROOT / "messages.txt").read_text(encoding="utf-8").splitlines()
            if ligne.strip()]

from maintai.llm import extraire_incident, ollama_incident


def un_eleve() -> dict:
    temps = []
    debut = time.perf_counter()
    for message in MESSAGES:
        t0 = time.perf_counter()
        try:
            inc = extraire_incident(message, ollama_incident)
            ok = True
            sortie = inc.model_dump()
        except ValueError as err:
            ok = False
            sortie = str(err)
            inc = None
        temps.append({"message": message, "secondes": round(time.perf_counter() - t0, 1),
                      "valide": ok, "sortie": sortie})
        del inc
    return {"total": round(time.perf_counter() - debut, 1), "messages": temps}


def adresse_locale() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    finally:
        s.close()


def main() -> int:
    res = {"messages": MESSAGES}
    ip = adresse_locale()
    try:
        r = httpx.post(f"http://{ip}:11434/api/chat", json={"model": "qwen2.5:1.5b", "stream": False,
                       "messages": [{"role": "user", "content": "bonjour"}]}, timeout=3)
        res["essai_reseau"] = {"ip": ip, "code": r.status_code}
    except httpx.HTTPError as err:                 # connexion refusée ou délai
        res["essai_reseau"] = {"ip": ip, "erreur": f"{type(err).__name__}: {err}"}
    print("Adresse locale:", ip, "->", res["essai_reseau"], flush=True)

    print("=== 1 élève, 5 messages ===", flush=True)
    res["un_eleve"] = un_eleve()
    print(f"total 1 élève : {res['un_eleve']['total']} s",
          [m["secondes"] for m in res["un_eleve"]["messages"]], flush=True)

    print("=== 3 élèves en même temps, 5 messages chacun ===", flush=True)
    debut = time.perf_counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        eleves = list(pool.map(lambda _: un_eleve(), range(3)))
    duree = round(time.perf_counter() - debut, 1)
    res["trois_eleves"] = {"duree_mur": duree,
                           "totaux": [e["total"] for e in eleves],
                           "messages": eleves}
    print(f"durée murale 3 élèves : {duree} s ; totaux par élève : {[e['total'] for e in eleves]}",
          flush=True)
    for i, e in enumerate(eleves, 1):
        print(f"  élève {i}:", [m["secondes"] for m in e["messages"]], flush=True)

    (ROOT / "reports" / "serveur_exercice.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Écrit reports/serveur_exercice.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

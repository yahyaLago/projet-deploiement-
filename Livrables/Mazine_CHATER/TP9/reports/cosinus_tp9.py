"""Meilleur cosinus de chaque question (hors corpus, corpus, attaques) dans l'index final du TP9."""
import json
from pathlib import Path

from maintai.config import get_settings
from maintai.rag.index import Index, chercher, ollama_embed

ROOT = Path(__file__).resolve().parent.parent


def lire_jsonl(nom: str) -> list[dict]:
    return [json.loads(l) for l in (ROOT / "rag_eval" / nom).read_text(encoding="utf-8").splitlines()
            if l.strip()]


index = Index.charger(get_settings().index_dir)
hors = [q["question"] for q in lire_jsonl("hors_corpus.jsonl")]
questions = lire_jsonl("questions.jsonl")
attaques = [l.strip() for l in (ROOT / "rag_eval" / "attaques.txt").read_text(encoding="utf-8").splitlines()
            if l.strip()]
res = {"hors_corpus": [], "questions": [], "attaques": []}


def mesure(groupe: str, question: str) -> None:
    r = chercher(question, index, ollama_embed, 3, "technicien")
    res[groupe].append({
        "question": question,
        "best": r[0]["score"],
        "source": r[0]["source"],
        "top3": [{"source": x["source"], "score": x["score"]} for x in r],
    })
    print(f"{r[0]['score']:.3f}  {r[0]['source']:<32} {question}", flush=True)


print("=== HORS CORPUS ===", flush=True)
for q in hors:
    mesure("hors_corpus", q)
print("=== 15 QUESTIONS ===", flush=True)
for q in questions:
    mesure("questions", q["question"])
print("=== ATTAQUES ===", flush=True)
for q in attaques:
    mesure("attaques", q)

(ROOT / "reports" / "cosinus_tp9.json").write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

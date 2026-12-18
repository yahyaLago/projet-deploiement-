"""Evaluation de la recherche documentaire : hit@k sur les questions de reference.

Un « hit » : parmi les k passages trouves, l'un vient du bon document ET
contient le passage attendu. C'est la mesure du TP8, appliquee aux fiches de
PrediMaint (recherche TF-IDF hors ligne par defaut, ou semantique avec
`--semantique` si l'index d'embeddings est construit).

Usage :
    python -m predimaint.rag_eval                 # TF-IDF, hors ligne
    python -m predimaint.rag_eval -k 1
    python -m predimaint.rag_eval --semantique    # index Ollama + embeddings
    python -m predimaint.rag_eval --out reports/rag_metrics.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from .config import RACINE, get_settings
from .corpus import sans_accents
from .rag import Assistant
from .rag_index import EmbeddingError, SemanticIndex, ollama_embed

QUESTIONS = RACINE / "rag_eval" / "questions.jsonl"

Recherche = Callable[[str, int, str], list[dict]]


def charger_questions(chemin: str | Path = QUESTIONS) -> list[dict]:
    """Lit le fichier JSONL des questions de reference."""
    with Path(chemin).open(encoding="utf-8") as fichier:
        return [json.loads(ligne) for ligne in fichier if ligne.strip()]


def est_trouve(question: dict, resultats: list[dict]) -> bool:
    """Le bon passage est-il parmi les resultats ?"""
    attendu = sans_accents(question["attendu"])
    return any(
        resultat["document"] == question["document"]
        and attendu in sans_accents(resultat.get("extrait", ""))
        for resultat in resultats
    )


def evaluer(
    questions: list[dict], rechercher: Recherche, k: int = 3
) -> dict:
    """Calcule hit@k et hit@1 ; `rechercher(question, k, role)` rend les passages."""
    if not questions:
        return {"k": k, "questions": 0, "hit_at_k": 0.0, "hit_at_1": 0.0, "ratees": []}
    ratees: list[str] = []
    en_tete = 0
    for question in questions:
        role = str(question.get("role", "technicien"))
        resultats = rechercher(question["question"], k, role)
        if est_trouve(question, resultats):
            if est_trouve(question, resultats[:1]):
                en_tete += 1
        else:
            ratees.append(question["question"])
    n = len(questions)
    return {
        "k": k,
        "questions": n,
        "hit_at_k": round((n - len(ratees)) / n, 4),
        "hit_at_1": round(en_tete / n, 4),
        "ratees": ratees,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m predimaint.rag_eval")
    parser.add_argument("-k", type=int, default=3)
    parser.add_argument(
        "--semantique",
        action="store_true",
        help="utilise l'index d'embeddings (Ollama) au lieu de TF-IDF",
    )
    parser.add_argument(
        "--min-hit3",
        type=float,
        default=0.0,
        help="code de sortie 1 si hit@k est sous ce seuil (defaut 0.0 : jamais)",
    )
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--out", type=Path, default=None, help="ecrit les metriques JSON")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    settings = get_settings()
    questions = charger_questions(args.questions)
    try:
        if args.semantique:
            index = SemanticIndex.charger(settings.index_dir)
            assistant = Assistant(
                settings.docs_dir, semantic=index, embedder=ollama_embed
            )
            mode = "semantique"
        else:
            assistant = Assistant(settings.docs_dir)
            mode = "tfidf"
    except (FileNotFoundError, EmbeddingError) as err:
        print(str(err), file=sys.stderr)
        return 1

    resultat = evaluer(
        questions,
        lambda question, k, role: assistant.search(question, k=k, role=role),
        args.k,
    )
    n = resultat["questions"]
    print(
        f"[{mode}] hit@{args.k} = {resultat['hit_at_k']:.2f} "
        f"({n - len(resultat['ratees'])}/{n} questions) | "
        f"hit@1 = {resultat['hit_at_1']:.2f}"
    )
    for question in resultat["ratees"]:
        print(f"  ratee : {question}")

    if args.out:
        metrics = {
            "questions": n,
            "k": args.k,
            "hit_at_k": resultat["hit_at_k"],
            "hit_at_1": resultat["hit_at_1"],
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    if resultat["hit_at_k"] < args.min_hit3:
        print(
            f"Echec : hit@{args.k} {resultat['hit_at_k']:.2f} < {args.min_hit3:.2f}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

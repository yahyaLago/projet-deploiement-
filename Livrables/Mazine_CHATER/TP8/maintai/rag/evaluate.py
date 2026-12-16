"""Évalue la recherche par le sens : hit@k sur les questions de référence.

Pour chaque question de `rag_eval/questions.jsonl`, on cherche les k morceaux
les plus proches et on regarde si le document attendu est parmi eux.

Usage :
    python -m maintai.rag.evaluate          (hit@3)
    python -m maintai.rag.evaluate -k 1     (hit@1)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from maintai.config import get_settings
from maintai.rag.index import Embedder, Index, chercher, ollama_embed


def charger_questions(chemin: Path) -> list[dict]:
    """Lit les questions de référence (une par ligne, champs question et source)."""
    with chemin.open(encoding="utf-8") as fichier:
        questions = [json.loads(ligne) for ligne in fichier if ligne.strip()]
    if not questions:
        raise ValueError(f"Aucune question dans {chemin}")
    for numero, question in enumerate(questions, start=1):
        if "question" not in question or "source" not in question:
            raise ValueError(f"Question {numero} incomplète dans {chemin} : {question}")
    return questions


def evaluer(
    questions: list[dict], index: Index, embed: Embedder, k: int = 3
) -> dict[str, object]:
    """Rend le taux de réussite hit@k et la liste des questions ratées."""
    trouvees = 0
    ratees: list[str] = []
    for question in questions:
        resultats = chercher(question["question"], index, embed, k)
        sources = [resultat["source"] for resultat in resultats]
        if question["source"] in sources:
            trouvees += 1
        else:
            ratees.append(question["question"])
    total = len(questions)
    return {
        "hit": trouvees / total,
        "trouvees": trouvees,
        "total": total,
        "ratees": ratees,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m maintai.rag.evaluate")
    parser.add_argument("-k", type=int, default=3, help="nombre de morceaux rendus par question")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    settings = get_settings()

    questions = charger_questions(settings.eval_dir / "questions.jsonl")
    index = Index.charger(settings.index_dir)
    resultat = evaluer(questions, index, ollama_embed, args.k)
    print(
        f"hit@{args.k} = {resultat['hit']:.2f} "
        f"({resultat['trouvees']}/{resultat['total']} questions)"
    )
    for question_ratee in resultat["ratees"]:
        print(f"  ratée : {question_ratee}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

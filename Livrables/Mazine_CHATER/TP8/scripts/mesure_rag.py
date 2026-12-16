"""Mesure du sprint 2 : hit@1 et hit@3 pour trois tailles de morceaux.

Pour chaque couple (taille, chevauchement), on construit l'index dans
index/taille_<taille>, on mesure la durée, puis on évalue les 15 questions de
rag_eval/questions.jsonl avec le vrai modèle d'embedding Ollama.

Usage (depuis TP8) :
    python -m scripts.mesure_rag
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from maintai.config import get_settings
from maintai.rag.evaluate import charger_questions, evaluer
from maintai.rag.index import construire_index, ollama_embed

ROOT = Path(__file__).resolve().parent.parent
TAILLES = [(30, 10), (60, 15), (150, 30)]


def main() -> int:
    reglages = get_settings()
    questions = charger_questions(reglages.eval_dir / "questions.jsonl")
    lignes = []
    for taille, chevauchement in TAILLES:
        dossier = ROOT / "index" / f"taille_{taille}"
        debut = time.perf_counter()
        index = construire_index(reglages.corpus_dir, ollama_embed, taille, chevauchement)
        index.enregistrer(dossier)
        duree = round(time.perf_counter() - debut, 1)

        hit1 = evaluer(questions, index, ollama_embed, k=1)
        hit3 = evaluer(questions, index, ollama_embed, k=3)
        ligne = {
            "taille": taille,
            "chevauchement": chevauchement,
            "morceaux": len(index.morceaux),
            "dimension": int(index.vecteurs.shape[1]),
            "duree_s": duree,
            "hit1": round(hit1["hit"], 3),
            "trouvees_1": hit1["trouvees"],
            "hit3": round(hit3["hit"], 3),
            "trouvees_3": hit3["trouvees"],
            "total": len(questions),
            "ratees_1": hit1["ratees"],
            "ratees_3": hit3["ratees"],
        }
        lignes.append(ligne)
        print(
            f"{taille:>3} mots / chevauchement {chevauchement:>2} : "
            f"{ligne['morceaux']:>3} morceaux, {duree:>5} s, "
            f"hit@1={ligne['hit1']:.2f} ({ligne['trouvees_1']}/{ligne['total']}), "
            f"hit@3={ligne['hit3']:.2f} ({ligne['trouvees_3']}/{ligne['total']})"
        )
        for ratee in hit3["ratees"]:
            print(f"    ratée hit@3 : {ratee}")

    dossier = ROOT / "reports"
    dossier.mkdir(exist_ok=True)
    (dossier / "sprint2.json").write_text(
        json.dumps({"resultats": lignes}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Rapport écrit : {dossier / 'sprint2.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

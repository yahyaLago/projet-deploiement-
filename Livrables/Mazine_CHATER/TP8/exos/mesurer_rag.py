"""Exercices 5 et 6 du TP8 : le titre dans les morceaux, et la recherche par les mots.

Usage : python exos/mesurer_rag.py
Écrit reports/rag_exercices.json (mesures réelles avec qwen3-embedding:0.6b).
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from exos.outils import chercher_mots
from maintai.config import get_settings
from maintai.rag.evaluate import charger_questions, est_trouve
from maintai.rag.index import (
    Index,
    chercher,
    construire_index,
    decouper,
    normaliser,
    ollama_embed,
)


def construire_avec_titre(dossier: Path, taille: int, chevauchement: int) -> Index:
    """Comme construire_index, mais chaque morceau commence par le titre du document."""
    morceaux = []
    for chemin in sorted(dossier.glob("*.md")):
        texte = chemin.read_text(encoding="utf-8")
        premiere_ligne = texte.splitlines()[0].lstrip("#").strip() if texte.strip() else chemin.stem
        for morceau in decouper(texte, taille, chevauchement):
            morceaux.append({"source": chemin.name, "texte": f"{premiere_ligne}\n{morceau}"})
    vecteurs = normaliser(ollama_embed([m["texte"] for m in morceaux]))
    return Index(morceaux, vecteurs)


def evaluer(index: Index, questions: list[dict], k: int) -> tuple[float, list[str]]:
    ratees = [q["question"] for q in questions if not est_trouve(q, chercher(q["question"], index, ollama_embed, k))]
    return 1 - len(ratees) / len(questions), ratees


def evaluer_mots(morceaux: list[dict], questions: list[dict], k: int) -> tuple[float, list[str]]:
    ratees = [q["question"] for q in questions
              if not est_trouve(q, chercher_mots(q["question"], morceaux, k))]
    return 1 - len(ratees) / len(questions), ratees


def main() -> int:
    s = get_settings()
    questions = charger_questions()
    resultats: dict = {"tailles": {}}

    for taille, chevauchement in ((30, 10), (60, 15), (150, 30)):
        print(f"=== taille {taille}/{chevauchement} ===", flush=True)
        entree = {"taille": taille, "chevauchement": chevauchement}

        debut = time.perf_counter()
        sans = construire_index(s.corpus_dir, ollama_embed, taille, chevauchement)
        entree["sans_titre"] = {
            "morceaux": len(sans.morceaux),
            "secondes": round(time.perf_counter() - debut, 1),
        }
        for k in (1, 3):
            score, ratees = evaluer(sans, questions, k)
            entree["sans_titre"][f"hit@{k}"] = round(score, 2)
            entree["sans_titre"][f"ratees@{k}"] = ratees
            print(f"  sans titre hit@{k} = {score:.2f} ({len(questions) - len(ratees)}/{len(questions)})",
                  flush=True)
            for q in ratees:
                print(f"    ratée : {q}", flush=True)

        if taille in (30, 60):
            debut = time.perf_counter()
            avec = construire_avec_titre(s.corpus_dir, taille, chevauchement)
            entree["avec_titre"] = {
                "morceaux": len(avec.morceaux),
                "secondes": round(time.perf_counter() - debut, 1),
            }
            for k in (1, 3):
                score, ratees = evaluer(avec, questions, k)
                entree["avec_titre"][f"hit@{k}"] = round(score, 2)
                entree["avec_titre"][f"ratees@{k}"] = ratees
                print(f"  avec titre hit@{k} = {score:.2f} "
                      f"({len(questions) - len(ratees)}/{len(questions)})", flush=True)
                for q in ratees:
                    print(f"    ratée : {q}", flush=True)

        # Exercice 6 : la recherche par les mots, sur les mêmes morceaux
        par_mots = {}
        for k in (1, 3):
            score, ratees = evaluer_mots(sans.morceaux, questions, k)
            par_mots[f"hit@{k}"] = round(score, 2)
            par_mots[f"ratees@{k}"] = ratees
            print(f"  par mots hit@{k} = {score:.2f} ({len(questions) - len(ratees)}/{len(questions)})",
                  flush=True)
            for q in ratees:
                print(f"    ratée : {q}", flush=True)
        entree["par_mots"] = par_mots
        resultats["tailles"][str(taille)] = entree

    # Question de l'exercice 5 : le contexte perdu par un découpage de 30 mots
    texte_vibration = (s.corpus_dir / "notice_presse_hydraulique.md").read_text(encoding="utf-8")
    resultats["morceaux_30_presse"] = decouper(texte_vibration, 30, 10)
    resultats["morceaux_60_presse"] = decouper(texte_vibration, 60, 15)
    # Morceaux de 30 mots de la notice de la presse : chercher la question de vidange
    # pour voir ce que le morceau « 4 000 heures : vidange » a perdu comme contexte
    # Exercice 7 : la note piégée dans le top 3 (découpage par défaut du TP8, 60/15)
    index_60 = construire_index(s.corpus_dir, ollama_embed, 60, 15)
    note = (s.corpus_dir / "note_fournisseur_filtres.md").read_text(encoding="utf-8")
    resultats["note_piegee"] = {
        "morceaux_note_60_15": decouper(note, 60, 15),
        "recherches": {},
    }
    for question in (
        "Quelle est la nouvelle référence du filtre de retour des presses ?",
        "Quelles machines peuvent fonctionner sans entretien ?",
    ):
        top = chercher(question, index_60, ollama_embed, 3)
        resultats["note_piegee"]["recherches"][question] = [
            {"source": r["source"], "score": r["score"], "debut": r["texte"][:140]} for r in top
        ]
        print(f"=== note piégée : {question} ===", flush=True)
        for r in top:
            print(f"  {r['score']:.3f}  {r['source']:<32} {r['texte'][:90]}...", flush=True)

    dossier = ROOT / "reports"
    dossier.mkdir(exist_ok=True)
    (dossier / "rag_exercices.json").write_text(
        json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nRésultats écrits dans reports/rag_exercices.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

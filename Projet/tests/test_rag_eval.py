"""Tests de l'evaluation de la recherche documentaire (hit@k), hors ligne."""

from __future__ import annotations

import json

from predimaint.config import RACINE
from predimaint.rag import Assistant
from predimaint.rag_eval import charger_questions, est_trouve, evaluer, main

FICHES = RACINE / "docs" / "fiches"
QUESTIONS = RACINE / "rag_eval" / "questions.jsonl"


def test_est_trouve_ignore_accents_casse_et_ordre_des_resultats():
    question = {"document": "a.md", "attendu": "Délai garanti"}
    resultats = [
        {"document": "autre.md", "extrait": "délai garanti"},
        {"document": "a.md", "extrait": "Le DELAI GARANTI est de 48 heures"},
    ]
    assert est_trouve(question, resultats) is True
    assert est_trouve(question, resultats[1:]) is True
    assert est_trouve(question, resultats[:1]) is False


def test_evaluer_calcule_hit_at_k_et_hit_at_1():
    questions = [
        {"question": "q1", "document": "a.md", "attendu": "bon"},
        {"question": "q2", "document": "b.md", "attendu": "attendu"},
        {"question": "q3", "document": "c.md", "attendu": "absent"},
    ]
    roles_vus: list[str] = []

    def rechercher(question: str, k: int, role: str) -> list[dict]:
        roles_vus.append(role)
        assert k == 3
        if question == "q1":
            return [{"document": "a.md", "extrait": "le bon passage"}]
        if question == "q2":
            return [
                {"document": "c.md", "extrait": "autre"},
                {"document": "b.md", "extrait": "l'attendu ici"},
            ]
        return []

    resultat = evaluer(questions, rechercher, k=3)
    assert resultat["questions"] == 3
    assert resultat["hit_at_k"] == 0.6667
    assert resultat["hit_at_1"] == 0.3333
    assert resultat["ratees"] == ["q3"]
    assert set(roles_vus) == {"technicien"}


def test_evaluer_transmet_le_role_de_la_question():
    questions = [
        {"question": "prix", "document": "t.md", "attendu": "6205", "role": "admin"},
        {"question": "usure", "document": "a.md", "attendu": "outil"},
    ]
    roles: list[str] = []

    def rechercher(question: str, k: int, role: str) -> list[dict]:
        roles.append(role)
        return []

    evaluer(questions, rechercher, k=3)
    assert roles == ["admin", "technicien"]


def test_evaluer_sans_question_renvoie_des_zeros():
    resultat = evaluer([], lambda question, k, role: [])
    assert resultat == {"k": 3, "questions": 0, "hit_at_k": 0.0, "hit_at_1": 0.0, "ratees": []}


def test_questions_de_reference_sont_completes_et_valides():
    questions = charger_questions(QUESTIONS)
    assert len(questions) >= 15
    for question in questions:
        assert {"question", "document", "attendu"} <= set(question)
        assert (FICHES / question["document"]).exists()
        assert question.get("role", "technicien") in {"technicien", "admin"}
    assert any(q.get("role") == "admin" for q in questions)


def test_recherche_tfidf_hors_ligne_atteint_le_seuil():
    """Garde-fou de non-regression sur les 17 questions de reference."""
    assistant = Assistant(FICHES)
    questions = charger_questions(QUESTIONS)
    resultat = evaluer(
        questions,
        lambda question, k, role: assistant.search(question, k=k, role=role),
        k=3,
    )
    assert resultat["hit_at_k"] >= 0.9, resultat["ratees"]
    assert resultat["hit_at_1"] >= 0.8, resultat["ratees"]


def test_cli_ecrit_les_metriques_et_respecte_le_seuil(tmp_path, monkeypatch):
    monkeypatch.setenv("PREDIMAINT_INDEX_DIR", str(tmp_path / "index-absent"))
    sortie = tmp_path / "rag.json"
    assert main(["--out", str(sortie), "--min-hit3", "0.9"]) == 0
    metrics = json.loads(sortie.read_text(encoding="utf-8"))
    assert set(metrics) == {"questions", "k", "hit_at_k", "hit_at_1"}
    assert metrics["questions"] == 17
    assert metrics["hit_at_k"] >= 0.9

    # Seuil impossible : code de sortie 1, la CI echouerait.
    assert main(["--min-hit3", "1.01"]) == 1

    # Mode semantique sans index : message clair et code 1.
    assert main(["--semantique"]) == 1

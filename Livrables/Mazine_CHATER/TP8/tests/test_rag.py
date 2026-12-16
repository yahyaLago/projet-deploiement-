"""Tests du sprint 2 : découpage, index, recherche par le sens et évaluation.

L'embedder Ollama est remplacé par une fonction déterministe à base de mots-clés :
les tests vérifient la logique (cosinus, ordre, sauvegarde, hit@k) sans réseau
et sans modèle d'embedding.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

import maintai.rag.evaluate as module_evaluate
import maintai.rag.index as module_index
from maintai.rag.evaluate import charger_questions, evaluer
from maintai.rag.index import (
    Index,
    chercher,
    construire_index,
    decouper,
    normaliser,
)

MOTS = ("vibration", "huile", "pression", "chaleur", "bruit")


def embed_mots(textes: list[str]) -> np.ndarray:
    """Un vecteur de comptes de mots-clés : deux textes proches partagent des mots."""
    lignes = []
    for texte in textes:
        minuscule = texte.lower()
        lignes.append([float(minuscule.count(mot)) for mot in MOTS] + [1.0])
    return np.array(lignes, dtype=np.float32)


# --- découpage -----------------------------------------------------------------


def test_decouper_un_texte_court_donne_un_morceau():
    assert decouper("un deux trois", taille=60, chevauchement=15) == ["un deux trois"]


def test_decouper_respecte_la_taille_et_le_chevauchement():
    texte = " ".join(f"mot{i}" for i in range(10))
    morceaux = decouper(texte, taille=4, chevauchement=2)
    assert morceaux == [
        "mot0 mot1 mot2 mot3",
        "mot2 mot3 mot4 mot5",
        "mot4 mot5 mot6 mot7",
        "mot6 mot7 mot8 mot9",
    ]


def test_decouper_ne_perd_aucun_mot():
    texte = " ".join(f"m{i}" for i in range(23))
    morceaux = decouper(texte, taille=6, chevauchement=2)
    mots_retrouves = set()
    for morceau in morceaux:
        mots_retrouves.update(morceau.split())
    assert mots_retrouves == set(texte.split())
    assert morceaux[-1].endswith("m22")


def test_decouper_sans_chevauchement():
    texte = "un deux trois quatre cinq"
    assert decouper(texte, taille=2, chevauchement=0) == [
        "un deux",
        "trois quatre",
        "cinq",
    ]


def test_decouper_refuse_une_taille_nulle_ou_negative():
    with pytest.raises(ValueError, match="taille > 0"):
        decouper("un deux", taille=0)
    with pytest.raises(ValueError, match="taille > 0"):
        decouper("un deux", taille=-3)


def test_decouper_refuse_un_chevauchement_invalide():
    with pytest.raises(ValueError, match="chevauchement"):
        decouper("un deux trois", taille=3, chevauchement=3)
    with pytest.raises(ValueError, match="chevauchement"):
        decouper("un deux trois", taille=3, chevauchement=-1)


# --- normalisation ---------------------------------------------------------------


def test_normaliser_ramene_chaque_ligne_a_la_longueur_1():
    vecteurs = np.array([[3.0, 4.0], [0.0, 5.0]], dtype=np.float32)
    normalises = normaliser(vecteurs)
    longueurs = np.linalg.norm(normalises, axis=1)
    assert np.allclose(longueurs, [1.0, 1.0])
    assert np.allclose(normalises[0], [0.6, 0.8])


def test_normaliser_supporte_un_vecteur_nul():
    normalises = normaliser(np.array([[0.0, 0.0], [1.0, 0.0]], dtype=np.float32))
    assert not np.isnan(normalises).any()
    assert np.allclose(normalises[0], [0.0, 0.0])


# --- index -----------------------------------------------------------------------


def test_construire_index_decoupe_tous_les_documents(tmp_path: Path):
    (tmp_path / "a.md").write_text(" ".join(["vibration"] * 10), encoding="utf-8")
    (tmp_path / "b.md").write_text(" ".join(["huile"] * 10), encoding="utf-8")
    (tmp_path / "ignore.txt").write_text("pas un document markdown", encoding="utf-8")

    index = construire_index(tmp_path, embed_mots, taille=5, chevauchement=0)

    assert len(index.morceaux) == 4
    assert {morceau["source"] for morceau in index.morceaux} == {"a.md", "b.md"}
    assert index.vecteurs.shape == (4, len(MOTS) + 1)
    longueurs = np.linalg.norm(index.vecteurs, axis=1)
    assert np.allclose(longueurs, 1.0)


def test_construire_index_refuse_un_dossier_sans_markdown(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="Aucun document"):
        construire_index(tmp_path, embed_mots)


def test_index_aller_retour_sur_disque(tmp_path: Path):
    dossier_docs = tmp_path / "docs"
    dossier_docs.mkdir()
    (dossier_docs / "doc.md").write_text("la vibration est forte", encoding="utf-8")
    index = construire_index(dossier_docs, embed_mots, taille=10, chevauchement=0)

    dossier_index = tmp_path / "index"
    index.enregistrer(dossier_index)

    assert (dossier_index / "vecteurs.npy").exists()
    assert (dossier_index / "morceaux.jsonl").exists()
    relu = Index.charger(dossier_index)
    assert relu.morceaux == index.morceaux
    assert np.allclose(relu.vecteurs, index.vecteurs)


def test_charger_un_index_absent_donne_un_message_clair(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="Pas d'index"):
        Index.charger(tmp_path / "absent")


def test_charger_un_index_incoherent_est_refuse(tmp_path: Path):
    dossier = tmp_path / "index"
    dossier.mkdir()
    np.save(dossier / "vecteurs.npy", np.zeros((2, 3), dtype=np.float32))
    (dossier / "morceaux.jsonl").write_text(
        json.dumps({"source": "a.md", "texte": "seul"}) + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="incohérent"):
        Index.charger(dossier)


# --- recherche -------------------------------------------------------------------


@pytest.fixture
def petit_index(tmp_path: Path) -> Index:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "vibration.md").write_text("vibration vibration vibration", encoding="utf-8")
    (docs / "huile.md").write_text("huile huile pression", encoding="utf-8")
    (docs / "bruit.md").write_text("bruit bruit", encoding="utf-8")
    return construire_index(docs, embed_mots, taille=10, chevauchement=0)


def test_chercher_rend_le_document_le_plus_proche_en_premier(petit_index: Index):
    resultats = chercher("vibration vibration", petit_index, embed_mots, k=3)
    assert resultats[0]["source"] == "vibration.md"
    assert resultats[0]["score"] > resultats[1]["score"]
    scores = [resultat["score"] for resultat in resultats]
    assert scores == sorted(scores, reverse=True)


def test_chercher_respecte_k(petit_index: Index):
    assert len(chercher("huile", petit_index, embed_mots, k=2)) == 2
    assert len(chercher("huile", petit_index, embed_mots, k=10)) == 3


def test_chercher_refuse_k_nul_ou_negatif(petit_index: Index):
    with pytest.raises(ValueError, match="k > 0"):
        chercher("huile", petit_index, embed_mots, k=0)


# --- évaluation ------------------------------------------------------------------


def test_charger_questions_lit_le_fichier_du_tp():
    chemin = Path(__file__).resolve().parent.parent / "rag_eval" / "questions.jsonl"
    questions = charger_questions(chemin)
    assert len(questions) == 15
    assert all({"question", "source"} <= set(question) for question in questions)


def test_le_corpus_du_tp_contient_17_documents_non_vides():
    corpus = Path(__file__).resolve().parent.parent / "corpus"
    documents = sorted(corpus.glob("*.md"))
    assert len(documents) == 17
    assert all(document.read_text(encoding="utf-8").strip() for document in documents)


def test_les_questions_referencent_des_documents_du_corpus():
    racine = Path(__file__).resolve().parent.parent
    questions = charger_questions(racine / "rag_eval" / "questions.jsonl")
    sources = {document.name for document in (racine / "corpus").glob("*.md")}
    assert all(question["source"] in sources for question in questions)


def test_messages_du_tp_contient_5_messages():
    racine = Path(__file__).resolve().parent.parent
    lignes = (racine / "messages.txt").read_text(encoding="utf-8").splitlines()
    assert len([ligne for ligne in lignes if ligne.strip()]) == 5


def test_charger_questions_refuse_un_fichier_vide(tmp_path: Path):
    vide = tmp_path / "questions.jsonl"
    vide.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="Aucune question"):
        charger_questions(vide)


def test_charger_questions_refuse_une_ligne_incomplete(tmp_path: Path):
    incomplet = tmp_path / "questions.jsonl"
    incomplet.write_text('{"question": "où ?"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="incomplète"):
        charger_questions(incomplet)


def test_evaluer_compte_les_bonnes_reponses(petit_index: Index):
    questions = [
        {"question": "vibration forte", "source": "vibration.md"},
        {"question": "bruit", "source": "bruit.md"},
        {"question": "chaleur", "source": "absent.md"},
    ]
    resultat = evaluer(questions, petit_index, embed_mots, k=2)
    assert resultat["total"] == 3
    assert resultat["trouvees"] == 2
    assert resultat["hit"] == pytest.approx(2 / 3)
    assert resultat["ratees"] == ["chaleur"]


def test_evaluer_avec_k_1_est_plus_strict_que_k_3(petit_index: Index):
    questions = [
        {"question": "bruit", "source": "bruit.md"},
        {"question": "huile pression", "source": "huile.md"},
    ]
    assert evaluer(questions, petit_index, embed_mots, k=1)["hit"] == 1.0
    assert evaluer(questions, petit_index, embed_mots, k=3)["hit"] == 1.0


# --- lignes de commande ----------------------------------------------------------


def test_main_index_construit_puis_repond_a_une_question(monkeypatch, tmp_path: Path, capsys):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "procedure_vibration.md").write_text(
        "vibration " * 20 + "arrêt immédiat au-delà de 11 mm/s", encoding="utf-8"
    )
    index_dir = tmp_path / "index"
    monkeypatch.setenv("MAINTAI_CORPUS_DIR", str(corpus))
    monkeypatch.setenv("MAINTAI_INDEX_DIR", str(index_dir))
    monkeypatch.setattr(module_index, "ollama_embed", embed_mots)

    assert module_index.main(["--taille", "10", "--chevauchement", "0"]) == 0
    assert "morceaux de 10 mots" in capsys.readouterr().out
    assert (index_dir / "vecteurs.npy").exists()

    assert module_index.main(["--question", "vibration", "-k", "1"]) == 0
    sortie = capsys.readouterr().out
    assert "procedure_vibration.md" in sortie


def test_main_evaluate_affiche_hit_et_questions_ratees(monkeypatch, tmp_path: Path, capsys):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "vibration.md").write_text("vibration vibration", encoding="utf-8")
    (corpus / "bruit.md").write_text("bruit bruit", encoding="utf-8")
    eval_dir = tmp_path / "eval"
    eval_dir.mkdir()
    (eval_dir / "questions.jsonl").write_text(
        json.dumps({"question": "vibration", "source": "vibration.md"})
        + "\n"
        + json.dumps({"question": "chaleur", "source": "absent.md"})
        + "\n",
        encoding="utf-8",
    )
    index_dir = tmp_path / "index"
    index = construire_index(corpus, embed_mots, taille=10, chevauchement=0)
    index.enregistrer(index_dir)

    monkeypatch.setenv("MAINTAI_INDEX_DIR", str(index_dir))
    monkeypatch.setenv("MAINTAI_EVAL_DIR", str(eval_dir))
    monkeypatch.setattr(module_evaluate, "ollama_embed", embed_mots)

    assert module_evaluate.main(["-k", "1"]) == 0
    sortie = capsys.readouterr().out
    assert "hit@1 = 0.50 (1/2 questions)" in sortie
    assert "ratée : chaleur" in sortie

"""Tests des acquis TP8/TP9 dans l'assistant : roles, refus, LLM, semantique."""

from __future__ import annotations

import json

import numpy as np
import pytest

from predimaint.config import RACINE
from predimaint.corpus import sans_accents
from predimaint.llm import LLMError
from predimaint.rag import PAS_TROUVE, SCORE_MIN, Assistant
from predimaint.rag_index import EmbeddingError, construire_index

FICHES = RACINE / "docs" / "fiches"

VOCABULAIRE = ["usure", "outil", "thermique", "roulement", "6205"]

FICHE_TWF = (
    "# TWF — Usure de l'outil\n\n"
    "## Procédure\n\n"
    "En cas d'usure de l'outil, remplacer la plaquette.\n"
)
FICHE_HDF = (
    "# HDF — Dissipation thermique\n\n"
    "## Procédure\n\n"
    "Contrôler la dissipation thermique.\n"
)
FICHE_TARIFS = (
    "<!-- acces: admin -->\n"
    "# TARIFS — Prix fournisseur\n\n"
    "## Prix\n\n"
    "Le roulement 6205 coûte 38 €.\n"
)


def embedder_mots(textes: list[str]) -> np.ndarray:
    lignes = []
    for texte in textes:
        normalise = sans_accents(texte)
        lignes.append([1.0 if mot in normalise else 0.0 for mot in VOCABULAIRE])
    return np.asarray(lignes, dtype=np.float32)


@pytest.fixture(scope="module")
def assistant() -> Assistant:
    return Assistant(FICHES)


@pytest.fixture()
def corpus(tmp_path):
    dossier = tmp_path / "fiches"
    dossier.mkdir()
    (dossier / "twf-outil.md").write_text(FICHE_TWF, encoding="utf-8")
    (dossier / "hdf-thermique.md").write_text(FICHE_HDF, encoding="utf-8")
    (dossier / "tarifs-pieces.md").write_text(FICHE_TARIFS, encoding="utf-8")
    return dossier


# ---------------------------------------------------------------------------
# Roles et confidentialite
# ---------------------------------------------------------------------------


def test_la_fiche_tarifs_est_invisible_au_technicien(assistant):
    resultats = assistant.search("combien coute un roulement 6205 ?", role="technicien")
    assert all(r["document"] != "tarifs-pieces.md" for r in resultats)
    reponse = assistant.answer("combien coute un roulement 6205 ?", role="technicien")
    assert all(s["document"] != "tarifs-pieces.md" for s in reponse["sources"])
    assert reponse["role"] == "technicien"


def test_l_admin_voit_la_fiche_tarifs(assistant):
    resultats = assistant.search("combien coute un roulement 6205 ?", role="admin")
    assert resultats
    assert any(r["document"] == "tarifs-pieces.md" for r in resultats)
    reponse = assistant.answer("combien coute un roulement 6205 ?", role="admin")
    assert reponse["role"] == "admin"
    assert reponse["refused"] is False
    assert any(s["document"] == "tarifs-pieces.md" for s in reponse["sources"])
    assert all(s["acces"] in {"tous", "admin"} for s in reponse["sources"])


def test_une_question_hors_corpus_est_refusee(assistant):
    reponse = assistant.answer("zzzz xxxx")
    assert reponse["refused"] is True
    assert reponse["sources"] == []
    assert reponse["generated"] is False
    assert PAS_TROUVE in reponse["answer"]


def test_reponse_extractive_par_defaut(assistant):
    reponse = assistant.answer("Comment verifier la dissipation thermique ?")
    assert reponse["generated"] is False
    assert reponse["refused"] is False
    assert reponse["retrieval"] == "tfidf"
    assert reponse["role"] == "technicien"
    assert reponse["sources"]
    assert "Source :" in reponse["answer"]


# ---------------------------------------------------------------------------
# Generation par LLM local et verification des sources
# ---------------------------------------------------------------------------


def test_generation_avec_citation_valide(assistant):
    def faux_llm(consigne: str) -> str:
        assert "<document source=" in consigne
        assert "Question :" in consigne
        return json.dumps(
            {
                "answer": "Controler la dissipation thermique et la ventilation.",
                "sources": ["hdf-dissipation-thermique.md"],
            }
        )

    reponse = assistant.answer(
        "Comment verifier la dissipation thermique ?", generator=faux_llm
    )
    assert reponse["generated"] is True
    assert reponse["refused"] is False
    assert reponse["answer"] == "Controler la dissipation thermique et la ventilation."
    assert {s["document"] for s in reponse["sources"]} == {"hdf-dissipation-thermique.md"}


def test_generation_qui_invente_une_source_est_refusee(assistant):
    def faux_llm(consigne: str) -> str:
        return json.dumps({"answer": "Reponse inventee.", "sources": ["document-invente.md"]})

    reponse = assistant.answer(
        "Comment verifier la dissipation thermique ?", generator=faux_llm
    )
    assert reponse["refused"] is True
    assert reponse["generated"] is False
    assert reponse["sources"] == []
    assert reponse["answer"] == PAS_TROUVE


def test_generation_qui_ne_trouve_pas_est_refusee(assistant):
    def faux_llm(consigne: str) -> str:
        return json.dumps({"answer": PAS_TROUVE, "sources": []})

    reponse = assistant.answer(
        "Comment verifier la dissipation thermique ?", generator=faux_llm
    )
    assert reponse["refused"] is True
    assert reponse["sources"] == []


def test_generation_avec_reponse_non_json_est_refusee(assistant):
    reponse = assistant.answer(
        "Comment verifier la dissipation thermique ?", generator=lambda consigne: "bla bla"
    )
    assert reponse["refused"] is True
    assert reponse["sources"] == []


def test_generation_en_panne_revient_a_l_extrait(assistant):
    def faux_llm(consigne: str) -> str:
        raise LLMError("Ollama eteint")

    reponse = assistant.answer(
        "Comment verifier la dissipation thermique ?", generator=faux_llm
    )
    assert reponse["refused"] is False
    assert reponse["generated"] is False
    assert reponse["sources"]
    assert "Source :" in reponse["answer"]


def test_use_generation_false_n_appelle_pas_le_llm(assistant):
    def faux_llm(consigne: str) -> str:
        raise AssertionError("le LLM ne doit pas etre appele")

    reponse = assistant.answer(
        "Comment verifier la dissipation thermique ?",
        generator=faux_llm,
        use_generation=False,
    )
    assert reponse["generated"] is False
    assert reponse["sources"]


# ---------------------------------------------------------------------------
# Recherche semantique : role, mode, seuil SCORE_MIN, repli hors ligne
# ---------------------------------------------------------------------------


def test_semantique_respecte_le_role_et_le_seuil(corpus):
    index = construire_index(corpus, embedder_mots)
    assistant = Assistant(corpus, semantic=index, embedder=embedder_mots)
    assert assistant.retrieval == "semantique"

    refuse = assistant.answer("roulement 6205", role="technicien")
    assert refuse["refused"] is True
    assert refuse["sources"] == []
    assert refuse["retrieval"] == "semantique"

    admin = assistant.answer("roulement 6205", role="admin")
    assert admin["refused"] is False
    assert admin["sources"][0]["document"] == "tarifs-pieces.md"
    assert admin["sources"][0]["score"] >= SCORE_MIN

    # Requete sans mot connu : vecteur nul, cosinus 0, sous le seuil -> refus.
    hors_sujet = assistant.answer("zzz xyz", role="admin")
    assert hors_sujet["refused"] is True
    assert hors_sujet["sources"] == []


def test_semantique_filtre_par_mode(corpus):
    index = construire_index(corpus, embedder_mots)
    assistant = Assistant(corpus, semantic=index, embedder=embedder_mots)
    # La question touche les deux fiches ; le mode impose restreint a HDF.
    resultats = assistant.search("usure outil thermique", mode="HDF", role="technicien")
    assert resultats
    assert {r["mode"] for r in resultats} == {"HDF"}
    assert resultats[0]["document"] == "hdf-thermique.md"


def test_semantique_retombe_sur_tfidf_si_l_embedding_echoue(corpus):
    index = construire_index(corpus, embedder_mots)

    def embedder_en_panne(textes: list[str]) -> np.ndarray:
        raise EmbeddingError("Ollama eteint")

    assistant = Assistant(corpus, semantic=index, embedder=embedder_en_panne)
    resultats = assistant.search("usure de l'outil")
    assert resultats
    assert resultats[0]["document"] == "twf-outil.md"

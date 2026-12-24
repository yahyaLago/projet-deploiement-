"""TP10 - sprint 3 : la fiche du modele dit la meme chose que le code."""
from pathlib import Path

import maintai
from maintai.config import get_settings

ROOT = Path(__file__).resolve().parent.parent
FICHE = (ROOT / "docs" / "model_card.md").read_text(encoding="utf-8")


def test_la_fiche_donne_le_seuil_du_code():
    seuil = f"{get_settings().threshold:.2f}".replace(".", ",")
    assert f"Seuil utilisé : {seuil}" in FICHE


def test_la_fiche_donne_la_version_du_code():
    assert f"Version : {maintai.__version__}" in FICHE


def test_la_fiche_n_a_plus_de_todo():
    assert "TODO" not in FICHE


def test_la_fiche_documente_les_limites_et_les_couts():
    assert "Limites" in FICHE
    assert "Ce que le modèle ne sait pas faire" in FICHE
    assert "10 000" in FICHE and "1 500" in FICHE


def test_la_fiche_est_lue_par_la_documentation_du_projet():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/model_card.md" in readme

"""Tests de la fiche du modele PrediMaint (TP10) : elle dit la meme chose que le code."""

from __future__ import annotations

import json
from pathlib import Path

from predimaint.config import VERSION

ROOT = Path(__file__).resolve().parent.parent
FICHE = (ROOT / "docs" / "model_card.md").read_text(encoding="utf-8")


def test_la_fiche_donne_le_seuil_du_modele_mesure():
    metrics = json.loads((ROOT / "reports" / "metrics.json").read_text(encoding="utf-8"))
    seuil = f"{metrics['threshold']:.2f}".replace(".", ",")
    assert f"Seuil utilisé : {seuil}" in FICHE


def test_la_fiche_donne_la_version_du_code():
    assert f"Version : {VERSION}" in FICHE


def test_la_fiche_n_a_plus_de_todo():
    assert "TODO" not in FICHE


def test_la_fiche_documente_les_couts_les_limites_et_ce_que_le_modele_ignore():
    assert "Limites" in FICHE
    assert "Ce que le modèle ne sait pas faire" in FICHE
    assert "10 000" in FICHE and "1 500" in FICHE


def test_la_fiche_est_lue_par_le_readme():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/model_card.md" in readme


def test_le_readme_lie_l_adr_du_seuil():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/adr/009-seuil-par-le-cout.md" in readme

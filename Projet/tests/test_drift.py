"""Tests de la detection de derive des entrees (TP7)."""

from __future__ import annotations

import json

import joblib
import pandas as pd

from predimaint.data import make_synthetic
from predimaint.drift import (
    COLONNES_BRUTES,
    MIN_RELEVES,
    analyser_derive,
    charger_releves,
    main,
    mean_shift,
)
from predimaint.features import FEATURES, add_features


def _reference(df: pd.DataFrame) -> dict[str, dict[str, float]]:
    enrichi = add_features(df)
    return {
        "mean": {c: float(enrichi[c].mean()) for c in FEATURES},
        "std": {c: float(enrichi[c].std()) for c in FEATURES},
    }


def _ecrire_releves(chemin, df: pd.DataFrame) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8") as fichier:
        for ligne in df[COLONNES_BRUTES].to_dict(orient="records"):
            fichier.write(json.dumps(ligne) + "\n")


def test_mean_shift_ecart_en_ecarts_types():
    reference = pd.Series([0.0, 2.0])  # moyenne 1, ecart-type ~1,414
    assert mean_shift(reference, pd.Series([0.0, 2.0])) == 0.0
    assert mean_shift(reference, pd.Series([4.0, 6.0])) > 2.0
    # Reference constante : identique -> 0, different -> infini.
    assert mean_shift(pd.Series([5.0, 5.0]), pd.Series([5.0, 5.0])) == 0.0
    assert mean_shift(pd.Series([5.0, 5.0]), pd.Series([6.0, 6.0])) == float("inf")


def test_charger_releves_sans_fichier_renvoie_un_tableau_vide(tmp_path):
    releves = charger_releves(tmp_path / "absent.jsonl")
    assert releves.empty
    for colonne in COLONNES_BRUTES:
        assert colonne in releves.columns


def test_moins_de_releves_que_le_minimum_ne_prononce_pas_de_derive(tmp_path):
    df = make_synthetic(n=MIN_RELEVES - 1, seed=3)
    chemin = tmp_path / "predictions.jsonl"
    _ecrire_releves(chemin, df)
    rapport = analyser_derive(_reference(make_synthetic(n=500, seed=9)), chemin)
    assert rapport["n_releves"] == MIN_RELEVES - 1
    assert rapport["suffisant"] is False
    assert rapport["derive"] is False
    assert rapport["features"] == {}


def test_releves_semblables_a_la_reference_ne_derivent_pas(tmp_path):
    df = make_synthetic(n=200, seed=4)
    reference = _reference(df)
    chemin = tmp_path / "predictions.jsonl"
    _ecrire_releves(chemin, df.head(60))
    rapport = analyser_derive(reference, chemin)
    assert rapport["suffisant"] is True
    assert rapport["derive"] is False
    assert set(rapport["features"]) == set(FEATURES)
    assert all(not valeur["drift"] for valeur in rapport["features"].values())


def test_releves_decales_declenchent_une_derive(tmp_path):
    reference_df = make_synthetic(n=300, seed=5)
    reference = _reference(reference_df)
    current = reference_df.head(60).copy()
    current["tool_wear_min"] = current["tool_wear_min"] + 120
    chemin = tmp_path / "predictions.jsonl"
    _ecrire_releves(chemin, current)

    rapport = analyser_derive(reference, chemin, limit=0.5)
    assert rapport["suffisant"] is True
    assert rapport["derive"] is True
    assert rapport["features"]["tool_wear_min"]["drift"] is True
    assert rapport["features"]["tool_wear_min"]["shift"] > 0.5


def test_last_limite_la_fenetre_analysee(tmp_path):
    df = make_synthetic(n=300, seed=6)
    chemin = tmp_path / "predictions.jsonl"
    _ecrire_releves(chemin, df.head(80))
    rapport = analyser_derive(_reference(df), chemin, last=25)
    assert rapport["n_releves"] == 25
    assert rapport["suffisant"] is False  # 25 < 30


def test_cli_derive_renvoie_1_en_cas_de_derive(tmp_path, capsys):
    reference_df = make_synthetic(n=300, seed=7)
    modele = tmp_path / "model.joblib"
    joblib.dump({"reference": _reference(reference_df)}, modele)

    chemin = tmp_path / "predictions.jsonl"
    _ecrire_releves(chemin, reference_df.head(40))
    assert main(["--model", str(modele), "--logs", str(chemin)]) == 0
    sortie = capsys.readouterr().out
    assert "Pas de derive." in sortie

    decale = reference_df.head(40).copy()
    decale["torque_nm"] = decale["torque_nm"] + 25
    _ecrire_releves(chemin, decale)
    assert main(["--model", str(modele), "--logs", str(chemin)]) == 1
    sortie = capsys.readouterr().out
    assert "Derive sur" in sortie
    assert "torque_nm" in sortie


def test_cli_sans_modele_renvoie_2(tmp_path, capsys):
    assert main(["--model", str(tmp_path / "absent.joblib")]) == 2
    assert "Modele introuvable" in capsys.readouterr().err


def test_cli_modele_illisible_renvoie_2(tmp_path, capsys):
    modele = tmp_path / "model.joblib"
    modele.write_text("pas un joblib", encoding="utf-8")
    assert main(["--model", str(modele)]) == 2
    assert "Modele illisible" in capsys.readouterr().err


def test_cli_avec_trop_peu_de_releves_renvoie_0(tmp_path, capsys):
    reference_df = make_synthetic(n=300, seed=8)
    modele = tmp_path / "model.joblib"
    joblib.dump({"reference": _reference(reference_df)}, modele)
    assert main(["--model", str(modele), "--logs", str(tmp_path / "absent.jsonl")]) == 0
    assert "il en faut au moins 30" in capsys.readouterr().out

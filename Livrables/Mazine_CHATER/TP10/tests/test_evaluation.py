"""TP10 - sprint 1 : matrice de confusion, metriques, cout et seuil le moins cher."""
from maintai.config import get_settings
from maintai.data import load_data, split
from maintai.evaluation import (
    SEUILS,
    balayer,
    cout,
    matrice_confusion,
    meilleur_seuil,
    metriques,
    seuil_theorique,
)
from maintai.predict import Predictor


def test_matrice_confusion_compte_les_quatre_cas():
    cas = matrice_confusion([1, 1, 0, 0], [0.9, 0.2, 0.8, 0.1], 0.5)
    assert cas == {"vp": 1, "fp": 1, "fn": 1, "vn": 1}


def test_matrice_confusion_une_probabilite_egale_au_seuil_est_une_alerte():
    assert matrice_confusion([1], [0.3], 0.3)["vp"] == 1
    assert matrice_confusion([0], [0.3], 0.3)["fp"] == 1


def test_metriques_appliquent_les_trois_formules():
    # VP=2, FP=1, FN=1 : rappel 2/3, precision 2/3, F1 2/3.
    m = {"vp": 2, "fp": 1, "fn": 1, "vn": 2}
    assert metriques(m) == {"rappel": 0.667, "precision": 0.667, "f1": 0.667}


def test_metriques_valent_zero_si_le_denominateur_est_nul():
    assert metriques({"vp": 0, "fp": 2, "fn": 0, "vn": 0}) == {
        "rappel": 0.0,
        "precision": 0.0,
        "f1": 0.0,
    }
    assert metriques({"vp": 0, "fp": 0, "fn": 2, "vn": 0}) == {
        "rappel": 0.0,
        "precision": 0.0,
        "f1": 0.0,
    }


def test_cout_est_fn_fois_cout_panne_plus_fp_fois_cout_alerte():
    m = {"vp": 1, "fp": 1, "fn": 1, "vn": 2}
    assert cout(m, 10_000, 1_500) == 1 * 10_000 + 1 * 1_500
    assert cout(m, 2_000, 300) == 2_300


def test_seuil_theorique_est_le_rapport_des_couts():
    assert seuil_theorique() == 0.13
    assert seuil_theorique(cout_panne=9_000, cout_alerte=1_000) == 0.1


def test_meilleur_seuil_choisit_le_cout_le_plus_bas():
    lignes = [
        {"seuil": 0.9, "cout": 10_000},
        {"seuil": 0.5, "cout": 1_500},
        {"seuil": 0.1, "cout": 3_000},
    ]
    assert meilleur_seuil(lignes) == {"seuil": 0.5, "cout": 1_500}


def test_meilleur_seuil_garde_le_plus_haut_a_cout_egal():
    lignes = [
        {"seuil": 0.1, "cout": 0},
        {"seuil": 0.85, "cout": 0},
        {"seuil": 0.5, "cout": 0},
    ]
    assert meilleur_seuil(lignes) == {"seuil": 0.85, "cout": 0}


def test_balayer_couvre_005_a_095_et_le_seuil_du_code_est_le_moins_cher(
    trained_model,
):
    lignes = balayer([0], [0.1])
    assert [ligne["seuil"] for ligne in lignes] == SEUILS
    assert SEUILS[0] == 0.05 and SEUILS[-1] == 0.95
    assert {"vp", "fp", "fn", "vn", "rappel", "precision", "f1", "cout"} <= set(lignes[0])

    settings = get_settings()
    df = load_data(settings.data_path)
    _, X_test, _, y_test = split(df)
    predictor = Predictor.load(settings)
    proba = predictor.model.predict_proba(X_test[predictor.features])[:, 1]
    meilleur = meilleur_seuil(balayer(y_test, proba))
    assert settings.threshold == meilleur["seuil"]
    assert meilleur["cout"] >= 0

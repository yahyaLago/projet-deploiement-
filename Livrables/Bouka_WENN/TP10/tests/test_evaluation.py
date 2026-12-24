"""TP10 - sprint 1 : matrice de confusion, metriques, cout et seuil le moins cher."""
from maintai.config import get_settings
from maintai.data import load_data, split
from maintai.evaluation import (
    SEUILS,
    cout,
    matrice_confusion,
    meilleur_seuil,
    metriques,
    seuil_theorique,
    tableau_seuils,
)
from maintai.predict import Predictor


def test_matrice_confusion_compte_les_quatre_cas():
    cas = matrice_confusion([1, 1, 0, 0], [0.9, 0.2, 0.8, 0.1], 0.5)
    assert cas == {"vp": 1, "fp": 1, "fn": 1, "vn": 1}


def test_matrice_confusion_une_probabilite_egale_au_seuil_est_une_alerte():
    assert matrice_confusion([1], [0.3], 0.3)["vp"] == 1
    assert matrice_confusion([0], [0.3], 0.3)["fp"] == 1


def test_metriques_appliquent_les_trois_formules():
    y = [1, 1, 1, 0, 0, 0]
    p = [0.9, 0.8, 0.2, 0.7, 0.1, 0.05]
    m = metriques(y, p, 0.5)
    # VP=2, FP=1, FN=1 : rappel 2/3, precision 2/3, F1 2/3.
    assert m == {"rappel": 0.667, "precision": 0.667, "f1": 0.667}


def test_metriques_valent_zero_si_le_denominateur_est_nul():
    assert metriques([0, 0], [0.1, 0.2], 0.5) == {
        "rappel": 0.0,
        "precision": 0.0,
        "f1": 0.0,
    }
    assert metriques([1, 1], [0.1, 0.2], 0.5) == {
        "rappel": 0.0,
        "precision": 0.0,
        "f1": 0.0,
    }


def test_cout_est_fn_fois_cout_panne_plus_fp_fois_cout_alerte():
    y = [1, 1, 0, 0, 0]
    p = [0.9, 0.1, 0.8, 0.2, 0.1]
    # FN=1 (panne ratee), FP=1 (fausse alerte).
    assert cout(y, p, 0.5) == 1 * 10_000 + 1 * 1_500
    assert cout(y, p, 0.5, cout_panne=2_000, cout_alerte=300) == 2_300


def test_seuil_theorique_est_le_rapport_des_couts():
    assert seuil_theorique() == 0.13
    assert seuil_theorique(cout_panne=9_000, cout_alerte=1_000) == 0.1


def test_meilleur_seuil_choisit_le_cout_le_plus_bas():
    # A 0.9 : FN=1 -> 10 000 DH. A 0.5 : FP=1 -> 1 500 DH. A 0.1 : FN=0, FP=2 -> 3 000 DH.
    y = [1, 0, 0]
    p = [0.5, 0.55, 0.05]
    assert meilleur_seuil(y, p) == 0.5


def test_meilleur_seuil_garde_le_plus_haut_a_cout_egal():
    # Aucune erreur entre 0.1 et 0.85 : on garde le seuil le plus haut, 0.85.
    y = [1, 0]
    p = [0.85, 0.05]
    assert meilleur_seuil(y, p) == 0.85


def test_tableau_seuils_couvre_005_a_095_et_le_seuil_du_code_est_le_moins_cher(
    trained_model,
):
    lignes = tableau_seuils([0], [0.1])
    assert [ligne["seuil"] for ligne in lignes] == SEUILS
    assert SEUILS[0] == 0.05 and SEUILS[-1] == 0.95

    settings = get_settings()
    df = load_data(settings.data_path)
    _, X_test, _, y_test = split(df)
    predictor = Predictor.load(settings)
    proba = predictor.model.predict_proba(X_test[predictor.features])[:, 1]
    assert settings.threshold == meilleur_seuil(y_test, proba)
    assert cout(y_test, proba, settings.threshold) >= 0

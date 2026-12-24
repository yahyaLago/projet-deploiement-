"""Tests de l'evaluation par le cout des erreurs (TP10)."""

from __future__ import annotations

import pytest

from predimaint.evaluation import (
    COUT_FAUSSE_ALERTE,
    COUT_PANNE,
    SEUILS_COUT,
    cout_erreurs,
    matrice_confusion,
    meilleur_seuil_par_cout,
    metriques_cout,
    seuil_theorique,
    tableau_couts,
)


def test_matrice_confusion_compte_les_quatre_cas():
    cas = matrice_confusion([1, 1, 0, 0], [0.9, 0.2, 0.8, 0.1], 0.5)
    assert cas == {"tp": 1, "fp": 1, "fn": 1, "tn": 1}


def test_une_probabilite_egale_au_seuil_est_une_alerte():
    assert matrice_confusion([1], [0.3], 0.3)["tp"] == 1
    assert matrice_confusion([0], [0.3], 0.3)["fp"] == 1


def test_cout_est_fn_fois_panne_plus_fp_fois_alerte():
    assert cout_erreurs(10, 10) == 10 * 10_000 + 10 * 1_500
    assert cout_erreurs(1, 2, cout_panne=2_000, cout_fausse_alerte=300) == 2_600
    assert COUT_PANNE == 10_000.0
    assert COUT_FAUSSE_ALERTE == 1_500.0


def test_seuil_theorique_est_le_rapport_des_couts():
    assert seuil_theorique() == 0.13
    assert seuil_theorique(cout_panne=9_000, cout_fausse_alerte=1_000) == 0.1


def test_metriques_cout_renvoie_les_champs_attendus():
    y = [1, 1, 1, 0, 0, 0]
    p = [0.9, 0.8, 0.2, 0.7, 0.1, 0.05]
    ligne = metriques_cout(y, p, 0.5)
    assert ligne["seuil"] == 0.5
    assert ligne["fn"] == 1.0 and ligne["fp"] == 1.0
    assert ligne["rappel"] == pytest.approx(0.667, abs=0.001)
    assert ligne["cout"] == 11_500.0


def test_tableau_couts_couvre_005_a_095():
    lignes = tableau_couts([0, 1], [0.1, 0.9])
    assert [ligne["seuil"] for ligne in lignes] == SEUILS_COUT
    assert SEUILS_COUT[0] == 0.05 and SEUILS_COUT[-1] == 0.95


def test_meilleur_seuil_par_cout_choisit_le_moins_cher():
    # 0.9 : FN=1 (10 000) ; 0.5 : FP=1 (1 500) ; 0.1 : FN=0 et FP=2 (3 000).
    y = [1, 0, 0]
    p = [0.5, 0.55, 0.05]
    assert meilleur_seuil_par_cout(y, p)["seuil"] == 0.5


def test_meilleur_seuil_garde_le_plus_haut_a_cout_egal():
    # Aucune erreur entre 0.1 et 0.85 : on garde le seuil le plus haut, 0.85.
    y = [1, 0]
    p = [0.85, 0.05]
    assert meilleur_seuil_par_cout(y, p)["seuil"] == 0.85

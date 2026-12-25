"""TP10 - sprint 2 : importance globale et contributions locales exactes."""
import math

import joblib
import pytest

from maintai.config import FEATURES, get_settings
from maintai.explain import contributions, importance_globale

RELEVE = {
    "temperature_c": 72.5,
    "vibration_mm_s": 6.1,
    "load_pct": 85.0,
    "runtime_hours": 15_000,
}


@pytest.fixture
def modele(trained_model):
    return joblib.load(get_settings().model_path)


def test_importance_globale_respecte_l_ordre_des_features(modele):
    importance = importance_globale(modele)
    assert isinstance(importance, dict)
    assert list(importance) == FEATURES
    assert all(isinstance(coef, float) for coef in importance.values())
    assert set(importance) == set(FEATURES)


def test_contributions_base_plus_somme_egale_le_logit(modele):
    resultat = contributions(modele, RELEVE)
    total = resultat["base"] + sum(c["contribution"] for c in resultat["contributions"])
    assert total == pytest.approx(resultat["logit"], abs=0.002)
    probabilite = 1 / (1 + math.exp(-total))
    assert probabilite == pytest.approx(resultat["failure_probability"], abs=0.001)


def test_contributions_sont_triees_par_valeur_absolue_decroissante(modele):
    valeurs = [abs(c["contribution"]) for c in contributions(modele, RELEVE)["contributions"]]
    assert valeurs == sorted(valeurs, reverse=True)


def test_contributions_du_releve_d_exemple(modele):
    resultat = contributions(modele, RELEVE)
    assert resultat["base"] < 0
    assert set(resultat) == {"base", "contributions", "logit", "failure_probability"}
    assert all({"feature", "valeur", "standardisee", "contribution"} <= set(c) for c in resultat["contributions"])
    # Le releve est tres au-dessus des valeurs normales : le modele alerte.
    assert resultat["failure_probability"] > 0.5


def test_contributions_ne_dependent_pas_de_l_ordre_des_champs(modele):
    inverse = dict(reversed(list(RELEVE.items())))
    assert contributions(modele, RELEVE) == contributions(modele, inverse)

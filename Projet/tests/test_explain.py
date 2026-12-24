"""Tests de l'explication : importance globale et effet local (TP10)."""

from __future__ import annotations

import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from predimaint.explain import contributions_locales, importance_globale
from predimaint.features import FEATURES, reading_to_frame
from predimaint.predict import Predictor
from predimaint.schemas import SensorReading

SAINE = SensorReading(
    product_type="M",
    air_temperature_k=298.0,
    process_temperature_k=308.5,
    rotational_speed_rpm=1_550,
    torque_nm=40.0,
    tool_wear_min=5,
)
USEE = SensorReading(
    product_type="L",
    air_temperature_k=300.0,
    process_temperature_k=302.0,
    rotational_speed_rpm=1_200,
    torque_nm=70.0,
    tool_wear_min=240,
)


def test_importance_globale_respecte_l_ordre_des_features(modele_path):
    predictor = Predictor.load(modele_path)
    importance = importance_globale(predictor.model, FEATURES)
    assert list(importance) == FEATURES
    assert all(isinstance(valeur, float) for valeur in importance.values())
    # Les importances d'impurete d'une foret sont positives et somment a 1.
    assert all(valeur >= 0 for valeur in importance.values())
    assert sum(importance.values()) == pytest.approx(1.0, abs=0.01)


def test_importance_globale_garde_les_coefficients_d_un_modele_lineaire():
    modele = LogisticRegression().fit([[0.0], [1.0]], [0, 1])
    importance = importance_globale(modele, ["x"])
    assert list(importance) == ["x"]
    assert importance["x"] > 0


def test_importance_globale_refuse_un_modele_sans_importance():
    with pytest.raises(TypeError):
        importance_globale(object(), ["x"])


def test_contributions_locales_verifient_base_somme_et_residu(modele_path):
    predictor = Predictor.load(modele_path)
    ligne = reading_to_frame(USEE)
    reference = predictor.bundle["reference"]["mean"]
    detail = contributions_locales(
        predictor.probabilites, predictor.bundle["features"], ligne, reference
    )
    total = detail["base_probability"] + sum(
        item["contribution"] for item in detail["contributions"]
    )
    assert total + detail["residual"] == pytest.approx(
        detail["failure_probability"], abs=0.002
    )
    # Une foret n'est pas additive : le champ le dit explicitement.
    assert detail["method"] == "effet_de_retrait_valeur_moyenne"
    assert detail["additive"] is False


def test_contributions_locales_sont_triees_par_effet_decroissant(modele_path):
    predictor = Predictor.load(modele_path)
    ligne = reading_to_frame(USEE)
    detail = contributions_locales(
        predictor.probabilites,
        predictor.bundle["features"],
        ligne,
        predictor.bundle["reference"]["mean"],
    )
    valeurs = [abs(item["contribution"]) for item in detail["contributions"]]
    assert valeurs == sorted(valeurs, reverse=True)
    assert {"feature", "value", "contribution"} <= set(detail["contributions"][0])


def test_une_machine_usee_a_des_contributions_positives_et_un_risque_plus_eleve(
    modele_path,
):
    predictor = Predictor.load(modele_path)
    reference = predictor.bundle["reference"]["mean"]

    def _detail(reading: SensorReading) -> dict:
        return contributions_locales(
            predictor.probabilites,
            predictor.bundle["features"],
            reading_to_frame(reading),
            reference,
        )

    saine = _detail(SAINE)
    usee = _detail(USEE)
    assert usee["failure_probability"] > saine["failure_probability"]
    # La contrainte usure x couple porte le risque de surcharge / usure.
    assert usee["contributions"][0]["feature"] == "wear_torque"
    assert usee["contributions"][0]["contribution"] > 0


def test_les_contributions_ne_dependent_pas_de_l_ordre_des_colonnes(modele_path):
    predictor = Predictor.load(modele_path)
    reference = predictor.bundle["reference"]["mean"]
    ligne = reading_to_frame(USEE)
    inverse = ligne[list(reversed(ligne.columns))]
    detail = contributions_locales(
        predictor.probabilites, predictor.bundle["features"], ligne, reference
    )
    detail_inverse = contributions_locales(
        predictor.probabilites, predictor.bundle["features"], inverse, reference
    )
    assert detail == detail_inverse


def test_contributions_locales_avec_une_ligne_pandas_explicite(modele_path):
    """Garde-fou : la fonction attend un DataFrame d'une ligne, dans l'ordre FEATURES."""
    predictor = Predictor.load(modele_path)
    ligne = pd.DataFrame([{feature: 0.0 for feature in FEATURES}])[FEATURES]
    detail = contributions_locales(
        predictor.probabilites, FEATURES, ligne, {f: 0.0 for f in FEATURES}
    )
    assert detail["base_probability"] == pytest.approx(
        detail["failure_probability"], abs=1e-4
    )

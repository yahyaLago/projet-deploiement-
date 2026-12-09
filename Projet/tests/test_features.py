"""Tests des variables derivees."""

from __future__ import annotations

import math

import pandas as pd

from predimaint.features import FEATURES, add_features, reading_to_frame
from predimaint.schemas import SensorReading


def _ligne(product_type: str = "M") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "product_type": product_type,
                "air_temperature_k": 300.0,
                "process_temperature_k": 310.0,
                "rotational_speed_rpm": 1_500,
                "torque_nm": 40.0,
                "tool_wear_min": 10,
            }
        ]
    )


def test_ecart_thermique_et_puissance():
    enrichi = add_features(_ligne())
    assert enrichi.loc[0, "temp_diff_k"] == 10.0
    attendu = 40.0 * 1_500 * (2 * math.pi / 60)
    assert math.isclose(enrichi.loc[0, "power_w"], attendu, rel_tol=1e-9)


def test_contrainte_usure_couple():
    enrichi = add_features(_ligne())
    # 10 min d'usure x 40 N.m de couple.
    assert enrichi.loc[0, "wear_torque"] == 400.0


def test_encodage_du_type_en_indicatrices():
    assert add_features(_ligne("L")).loc[0, "type_M"] == 0
    assert add_features(_ligne("M")).loc[0, "type_M"] == 1
    assert add_features(_ligne("H")).loc[0, "type_H"] == 1
    # La reference L n'a aucune indicatrice active.
    assert add_features(_ligne("L")).loc[0, "type_H"] == 0


def test_reading_to_frame_respecte_l_ordre_des_variables():
    releve = SensorReading(
        product_type="H",
        air_temperature_k=300.0,
        process_temperature_k=310.0,
        rotational_speed_rpm=1_500,
        torque_nm=40.0,
        tool_wear_min=10,
    )
    ligne = reading_to_frame(releve)
    assert list(ligne.columns) == FEATURES
    assert ligne.loc[0, "type_H"] == 1

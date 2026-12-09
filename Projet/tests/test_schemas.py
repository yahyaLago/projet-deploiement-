"""Tests du contrat d'entree : bornes, champs manquants, champs inconnus."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from predimaint.schemas import SensorReading


def _valide(**remplacements):
    base = {
        "product_type": "M",
        "air_temperature_k": 298.1,
        "process_temperature_k": 308.6,
        "rotational_speed_rpm": 1_551,
        "torque_nm": 42.8,
        "tool_wear_min": 0,
    }
    base.update(remplacements)
    return base


def test_releve_nominal_accepte():
    releve = SensorReading(**_valide())
    assert releve.product_type == "M"
    assert releve.air_temperature_k == 298.1


def test_type_par_defaut():
    champs = _valide()
    champs.pop("product_type")
    assert SensorReading(**champs).product_type == "M"


@pytest.mark.parametrize(
    "champ, valeur",
    [
        ("air_temperature_k", 0),
        ("air_temperature_k", 400),
        ("process_temperature_k", 100),
        ("rotational_speed_rpm", -10),
        ("torque_nm", 1_000),
        ("tool_wear_min", -1),
    ],
)
def test_valeurs_hors_bornes_refusees(champ, valeur):
    with pytest.raises(ValidationError):
        SensorReading(**_valide(**{champ: valeur}))


def test_champ_inconnu_refuse():
    with pytest.raises(ValidationError):
        SensorReading(**_valide(vitesse=1_000))


def test_champ_manquant_refuse():
    champs = _valide()
    champs.pop("torque_nm")
    with pytest.raises(ValidationError):
        SensorReading(**champs)

"""Tests de comportement de PrediMaint : le modele repond comme l'atelier l'attend (TP10).

Ces tests ne verifient pas une formule mais un comportement :
- augmenter un facteur de risque fait monter la probabilite ;
- l'ordre des champs envoyes a l'API ne change rien ;
- une machine tres usee et surchargee declenche une alerte ;
- au seuil choisi, le rappel et le F2 restent au-dessus des criteres.
"""

from __future__ import annotations

import pytest
from sklearn.model_selection import train_test_split

from predimaint.data import make_synthetic, split_xy
from predimaint.predict import Predictor
from predimaint.schemas import SensorReading
from predimaint.train import compute_metrics

NORMAL = SensorReading(
    product_type="M",
    air_temperature_k=298.0,
    process_temperature_k=308.5,
    rotational_speed_rpm=1_550,
    torque_nm=40.0,
    tool_wear_min=5,
)

# Chaque variation represente un facteur de risque physique du cahier des charges.
FACTEURS_DE_RISQUE = {
    "couple_eleve": {"torque_nm": 75.0},  # surcharge / puissance hors plage
    "usure_outil": {"tool_wear_min": 240.0},  # usure excessive (TWF)
    "vitesse_faible": {"rotational_speed_rpm": 1_000.0},  # risque thermique (HDF)
}


def _predictor(modele_path) -> Predictor:
    return Predictor.load(modele_path)


@pytest.mark.parametrize("facteur", list(FACTEURS_DE_RISQUE))
def test_direction_un_facteur_de_risque_fait_monter_la_probabilite(
    modele_path, facteur
):
    predictor = _predictor(modele_path)
    reference = predictor.predict(NORMAL)["failure_probability"]
    risque = SensorReading(**dict(NORMAL.model_dump(), **FACTEURS_DE_RISQUE[facteur]))
    assert predictor.predict(risque)["failure_probability"] > reference


def test_invariance_l_ordre_des_champs_ne_change_rien(modele_path):
    predictor = _predictor(modele_path)
    champs = NORMAL.model_dump()
    inverse = SensorReading(**dict(reversed(list(champs.items()))))
    assert predictor.predict(inverse)["failure_probability"] == pytest.approx(
        predictor.predict(NORMAL)["failure_probability"]
    )


def test_machine_tres_usee_et_surchargee_depasse_le_seuil(modele_path):
    predictor = _predictor(modele_path)
    tres_usee = SensorReading(
        product_type="L",
        air_temperature_k=300.0,
        process_temperature_k=302.0,
        rotational_speed_rpm=1_200,
        torque_nm=70.0,
        tool_wear_min=240,
    )
    resultat = predictor.predict(tres_usee)
    assert resultat["failure_probability"] >= predictor.threshold
    assert resultat["prediction"] == 1
    assert resultat["alert_level"] == "high"


def test_qualite_minimale_au_seuil_choisi(modele_path):
    """Sur le jeu de test du modele de reference, rappel >= 0,85 et F2 >= 0,80."""
    predictor = _predictor(modele_path)
    # Meme jeu synthetique et meme decoupage que la fixture `model_dir`.
    df = make_synthetic(n=1_500, seed=11)
    X, y = split_xy(df)
    _, X_test, _, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42
    )
    proba = predictor.probabilites(X_test)
    metriques = compute_metrics(y_test, proba, predictor.threshold)
    assert metriques["recall"] >= 0.85
    assert metriques["f2"] >= 0.80

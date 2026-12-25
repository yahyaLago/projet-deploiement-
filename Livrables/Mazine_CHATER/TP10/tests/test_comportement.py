"""TP10 - sprint 3 : le modele se comporte comme le metier l'attend."""
import pytest

from maintai.config import get_settings
from maintai.data import load_data, split
from maintai.evaluation import matrice_confusion, metriques
from maintai.predict import Predictor

NORMAL = {
    "temperature_c": 60.0,
    "vibration_mm_s": 2.0,
    "load_pct": 50.0,
    "runtime_hours": 5_000,
}
HAUSSES = {
    "temperature_c": 10.0,
    "vibration_mm_s": 2.0,
    "load_pct": 20.0,
    "runtime_hours": 5_000,
}


def _predictor(trained_model) -> Predictor:
    return Predictor.load(get_settings())


@pytest.mark.parametrize("variable", ["temperature_c", "vibration_mm_s", "load_pct", "runtime_hours"])
def test_direction_augmenter_un_risque_augmente_la_probabilite(trained_model, variable):
    predictor = _predictor(trained_model)
    normal = predictor.predict(NORMAL)["failure_probability"]
    risque = dict(NORMAL)
    risque[variable] += HAUSSES[variable]
    assert predictor.predict(risque)["failure_probability"] > normal


def test_invariance_l_ordre_des_champs_ne_change_rien(trained_model):
    predictor = _predictor(trained_model)
    inverse = dict(reversed(list(NORMAL.items())))
    assert predictor.predict(NORMAL)["failure_probability"] == pytest.approx(
        predictor.predict(inverse)["failure_probability"]
    )


def test_machine_tres_usee_atteint_le_seuil(trained_model):
    predictor = _predictor(trained_model)
    tres_usee = {
        "temperature_c": 85.0,
        "vibration_mm_s": 9.0,
        "load_pct": 95.0,
        "runtime_hours": 19_000,
    }
    resultat = predictor.predict(tres_usee)
    assert resultat["failure_probability"] >= get_settings().threshold
    assert resultat["alert"] is True


def test_qualite_minimale_au_seuil_choisi(trained_model):
    settings = get_settings()
    df = load_data(settings.data_path)
    _, X_test, _, y_test = split(df)
    predictor = Predictor.load(settings)
    proba = predictor.model.predict_proba(X_test[predictor.features])[:, 1]
    m = metriques(matrice_confusion(y_test, proba, settings.threshold))
    assert m["rappel"] >= 0.85

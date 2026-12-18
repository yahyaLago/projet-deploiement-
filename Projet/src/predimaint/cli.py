"""Commande `predimaint-predict` : une prediction depuis le terminal (TP4).

Le service expose `/predict`, mais un technicien peut aussi verifier un releve
sans lancer l'API : la commande charge le meme bundle `model.joblib`, valide le
releve avec `SensorReading` (memes bornes que l'API) et affiche le score.

Usage :
    predimaint-predict M 298.1 308.6 1551 42.8 0
    predimaint-predict M 298.1 308.6 1551 42.8 0 --model models/model.joblib
    predimaint-predict --version

Codes de sortie : 0 prediction affichee, 1 modele introuvable, 2 releve invalide.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from .config import VERSION, get_settings
from .predict import Predictor
from .schemas import SensorReading


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="predimaint-predict",
        description="Probabilite de panne pour un releve de capteurs (sans API).",
    )
    parser.add_argument("product_type", choices=["L", "M", "H"], help="qualite du produit")
    parser.add_argument("air_temperature_k", type=float, help="temperature de l'air (K)")
    parser.add_argument(
        "process_temperature_k", type=float, help="temperature du processus (K)"
    )
    parser.add_argument("rotational_speed_rpm", type=float, help="vitesse (tr/min)")
    parser.add_argument("torque_nm", type=float, help="couple (N.m)")
    parser.add_argument("tool_wear_min", type=float, help="usure de l'outil (min)")
    parser.add_argument(
        "--model",
        type=Path,
        default=None,
        help="bundle joblib (par defaut PREDIMAINT_MODEL_PATH ou models/model.joblib)",
    )
    parser.add_argument("--version", action="version", version=f"predimaint {VERSION}")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    try:
        reading = SensorReading(
            product_type=args.product_type,
            air_temperature_k=args.air_temperature_k,
            process_temperature_k=args.process_temperature_k,
            rotational_speed_rpm=args.rotational_speed_rpm,
            torque_nm=args.torque_nm,
            tool_wear_min=args.tool_wear_min,
        )
    except ValidationError as err:
        print("Releve invalide :", file=sys.stderr)
        for erreur in err.errors():
            champ = erreur["loc"][0] if erreur["loc"] else "releve"
            print(f"  - {champ} : {erreur['msg']}", file=sys.stderr)
        return 2

    chemin = args.model or get_settings().model_path
    try:
        predictor = Predictor.load(chemin)
    except FileNotFoundError:
        print(f"Modele introuvable : {chemin}", file=sys.stderr)
        print(
            "Entrainez-le (python -m predimaint.train) ou indiquez --model.",
            file=sys.stderr,
        )
        return 1

    resultat = predictor.predict(reading)
    etat = "ALERTE" if resultat["prediction"] else "normal"
    print(
        f"Probabilite de panne : {resultat['failure_probability']:.1%} ({etat})"
    )
    print(
        f"Seuil {resultat['threshold']:.2f} · niveau {resultat['alert_level']} · "
        f"mode probable {resultat['likely_mode'] or 'aucun'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

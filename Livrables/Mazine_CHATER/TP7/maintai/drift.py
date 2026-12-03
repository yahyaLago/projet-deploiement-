"""Dérive des données : les relevés reçus ressemblent-ils encore à l'entraînement ?

Pour chaque variable, on compare la moyenne des relevés reçus à celle des
données d'entraînement, en nombre d'écarts-types de l'entraînement. Au-delà de
la limite, on signale une dérive.

    python -m maintai.drift                (lit data/sensors.csv et logs/predictions.jsonl)
    python -m maintai.drift --limit 0.3

Code de sortie : 0 si tout va bien, 1 si une variable dérive. Utilisable dans
un script ou dans la CI.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

from maintai.config import FEATURES, get_settings
from maintai.data import load_data

LIMITE = 0.5  # écart des moyennes, en écarts-types de l'entraînement
MIN_RELEVES = 30  # en dessous, la moyenne des relevés reçus n'est pas fiable


def mean_shift(reference: pd.Series, current: pd.Series) -> float:
    """Écart entre les deux moyennes, en écarts-types de la référence (0 = identiques)."""
    ecart_type = reference.std()
    difference = abs(current.mean() - reference.mean())
    if ecart_type == 0:
        # Référence constante : toute différence est un écart infiniment grand.
        return 0.0 if difference == 0 else float("inf")
    return float(difference / ecart_type)


def drift_report(
    reference: pd.DataFrame, current: pd.DataFrame, limit: float = LIMITE
) -> dict:
    """Écart et verdict pour chaque variable du modèle."""
    rapport = {}
    for feature in FEATURES:
        ecart = mean_shift(reference[feature], current[feature])
        rapport[feature] = {"shift": round(ecart, 2), "drift": ecart > limit}
    return rapport


def load_predictions(path: Path) -> pd.DataFrame:
    """Le journal des prédictions, ou un tableau vide s'il n'existe pas encore."""
    if not path.exists():
        return pd.DataFrame(columns=FEATURES)
    return pd.read_json(path, lines=True)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m maintai.drift")
    parser.add_argument(
        "--limit", type=float, default=LIMITE, help="écart toléré, en écarts-types"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or [])
    settings = get_settings()
    reference = load_data(settings.data_path)
    current = load_predictions(settings.predictions_log)

    if len(current) < MIN_RELEVES:
        print(
            f"{len(current)} relevés reçus : il en faut au moins {MIN_RELEVES} pour juger."
        )
        return 0

    report = drift_report(reference, current, args.limit)
    print(f"{len(current)} relevés reçus, comparés à {len(reference)} relevés d'entraînement")
    for feature, resultat in report.items():
        etat = "DÉRIVE" if resultat["drift"] else "ok"
        print(f"  {feature:<16} écart {resultat['shift']:>5.2f}   {etat}")

    en_derive = [nom for nom, resultat in report.items() if resultat["drift"]]
    if en_derive:
        print(
            f"Dérive sur : {', '.join(en_derive)}. "
            "Vérifiez les capteurs, puis réentraînez si besoin."
        )
        return 1

    print("Pas de dérive.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

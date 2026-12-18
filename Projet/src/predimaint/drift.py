"""Derive des donnees : les releves recus ressemblent-ils encore a l'entrainement ?

Pour chaque variable du modele, on compare la moyenne des releves recus (journal
`logs/predictions.jsonl`) a celle des donnees d'entrainement (statistiques de
reference rangees dans le bundle `model.joblib`), en nombre d'ecarts-types de
l'entrainement. Au-dela de la limite, on signale une derive (TP7).

    python -m predimaint.drift                (lit logs/predictions.jsonl)
    python -m predimaint.drift --limit 0.3
    python -m predimaint.drift --last 100     (ne regarde que les 100 derniers releves)

Code de sortie : 0 si tout va bien (ou pas assez de releves), 1 si une
variable derive, 2 si le modele ou le journal est illisible.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import joblib
import pandas as pd

from .config import get_settings
from .features import FEATURES, add_features

LIMITE = 0.5  # ecart des moyennes, en ecarts-types de l'entrainement
MIN_RELEVES = 30  # en dessous, la moyenne des releves recus n'est pas fiable

COLONNES_BRUTES = [
    "product_type",
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
]


def mean_shift(reference: pd.Series, current: pd.Series) -> float:
    """Ecart entre les deux moyennes, en ecarts-types de la reference (0 = identiques)."""
    ecart_type = float(reference.std())
    difference = abs(float(current.mean()) - float(reference.mean()))
    if ecart_type == 0:
        # Reference constante : toute difference est un ecart infiniment grand.
        return 0.0 if difference == 0 else float("inf")
    return difference / ecart_type


def _shift_depuis_stats(moyenne_ref: float, ecart_type_ref: float, moyenne: float) -> float:
    """Meme calcul que `mean_shift`, a partir des statistiques du bundle."""
    difference = abs(moyenne - moyenne_ref)
    if ecart_type_ref <= 0:
        return 0.0 if difference == 0 else float("inf")
    return difference / ecart_type_ref


def drift_report(
    reference: pd.DataFrame, current: pd.DataFrame, limit: float = LIMITE
) -> dict[str, dict]:
    """Ecart et verdict pour chaque variable du modele."""
    rapport: dict[str, dict] = {}
    for feature in FEATURES:
        ecart = mean_shift(reference[feature], current[feature])
        rapport[feature] = {"shift": round(ecart, 2), "drift": ecart > limit}
    return rapport


def charger_releves(path: str | Path) -> pd.DataFrame:
    """Le journal des predictions, ou un tableau vide s'il n'existe pas encore."""
    path = Path(path)
    if not path.exists():
        return pd.DataFrame(columns=["time", *COLONNES_BRUTES])
    return pd.read_json(path, lines=True)


def analyser_derive(
    reference: dict[str, dict[str, float]],
    predictions_path: str | Path,
    limit: float = LIMITE,
    last: int | None = None,
) -> dict:
    """Compare les N derniers releves recus aux moyennes/ecarts-types d'entrainement.

    `reference` est le dictionnaire `bundle["reference"]` : {"mean": {...}, "std": {...}}.
    """
    releves = charger_releves(predictions_path)
    if last:
        releves = releves.tail(last)
    n_releves = int(len(releves))

    vide = {
        "n_releves": n_releves,
        "suffisant": False,
        "limit": limit,
        "derive": False,
        "features": {},
    }
    if n_releves < MIN_RELEVES or not set(COLONNES_BRUTES).issubset(releves.columns):
        return vide

    enrichis = add_features(releves[COLONNES_BRUTES].copy())
    moyennes_ref = reference.get("mean", {})
    ecarts_ref = reference.get("std", {})
    features: dict[str, dict] = {}
    for feature in FEATURES:
        if feature not in moyennes_ref or feature not in ecarts_ref:
            continue
        ecart = _shift_depuis_stats(
            float(moyennes_ref[feature]),
            float(ecarts_ref[feature]),
            float(enrichis[feature].mean()),
        )
        features[feature] = {"shift": round(ecart, 2), "drift": ecart > limit}

    return {
        "n_releves": n_releves,
        "suffisant": True,
        "limit": limit,
        "derive": any(valeur["drift"] for valeur in features.values()),
        "features": features,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m predimaint.drift")
    parser.add_argument(
        "--limit", type=float, default=LIMITE, help="ecart tolere, en ecarts-types"
    )
    parser.add_argument(
        "--last",
        type=int,
        default=None,
        help="ne comparer que les N derniers releves (fenetre recente)",
    )
    parser.add_argument("--logs", type=Path, default=None, help="journal des predictions")
    parser.add_argument("--model", type=Path, default=None, help="bundle model.joblib")
    args = parser.parse_args(argv or sys.argv[1:])

    settings = get_settings()
    chemin_logs = args.logs or settings.predictions_log
    chemin_modele = args.model or settings.model_path
    if not chemin_modele.exists():
        print(f"Modele introuvable : {chemin_modele}", file=sys.stderr)
        return 2
    try:
        bundle = joblib.load(chemin_modele)
    except (OSError, ValueError) as err:
        print(f"Modele illisible : {err}", file=sys.stderr)
        return 2

    rapport = analyser_derive(
        bundle.get("reference", {}), chemin_logs, args.limit, args.last
    )
    if not rapport["suffisant"]:
        print(
            f"{rapport['n_releves']} releves recus : il en faut au moins {MIN_RELEVES} pour juger."
        )
        return 0

    fenetre = f"les {rapport['n_releves']} derniers" if args.last else f"{rapport['n_releves']}"
    print(f"{fenetre} releves recus, compares aux statistiques d'entrainement")
    for feature, resultat in rapport["features"].items():
        etat = "DERIVE" if resultat["drift"] else "ok"
        print(f"  {feature:<24} ecart {resultat['shift']:>5.2f}   {etat}")

    if rapport["derive"]:
        en_derive = [nom for nom, res in rapport["features"].items() if res["drift"]]
        print(
            f"Derive sur : {', '.join(en_derive)}. "
            "Verifiez les capteurs, puis reentrainez si besoin."
        )
        return 1
    print("Pas de derive.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

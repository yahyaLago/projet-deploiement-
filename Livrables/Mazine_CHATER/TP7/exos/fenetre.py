"""Exercice 3 : un journal de 200 relevés normaux + 40 relevés chauds.

Sans option, les 40 chauds sont noyés dans 240 relevés : l'écart passe sous le
seuil. Avec --last, on ne compare que la fin du journal : la dérive apparaît.
Ce script mesure les quatre fenêtres demandées (tout, 100, 50, 30) sans passer
par l'API : il écrit un journal dans un dossier temporaire et lance la commande
réelle `python -m maintai.drift`.

    python exos/fenetre.py
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

from maintai.dataset import make_dataset

ICI = Path(__file__).resolve().parent
PROJET = ICI.parent
DATA = PROJET / "data" / "sensors.csv"


def ecart_temperature(sortie: str) -> str:
    """La ligne de temperature_c dans la sortie de drift."""
    for ligne in sortie.splitlines():
        if "temperature_c" in ligne:
            return ligne.strip()
    return sortie.strip().splitlines()[0] if sortie.strip() else "(rien)"


def main() -> int:
    if not DATA.exists():
        print("data/sensors.csv absent : génération...")
        subprocess.run([sys.executable, "-m", "maintai.dataset"], cwd=PROJET, check=True)

    normaux = make_dataset(200, seed=1)
    chauds = make_dataset(40, seed=2)
    chauds["temperature_c"] += 15
    journal = pd.concat([normaux, chauds])

    dossier = Path(tempfile.mkdtemp(prefix="maintai_fenetre_"))
    (dossier / "logs").mkdir()
    (dossier / "logs" / "predictions.jsonl").write_text(
        journal.to_json(orient="records", lines=True), encoding="utf-8"
    )

    env = {
        **os.environ,
        "MAINTAI_DATA_PATH": str(DATA),
        "MAINTAI_LOG_DIR": str(dossier / "logs"),
    }

    print(f"journal : {len(journal)} relevés (200 normaux, 40 à +15 °C)")
    print(f"{'fenêtre':<12} {'code':>4}  écart temperature_c")
    for etiquette, option in (
        ("tout", []),
        ("--last 100", ["--last", "100"]),
        ("--last 50", ["--last", "50"]),
        ("--last 30", ["--last", "30"]),
    ):
        resultat = subprocess.run(
            [sys.executable, "-m", "maintai.drift", *option],
            cwd=PROJET,
            env=env,
            capture_output=True,
            text=True,
            check=False,  # le code 1 est un résultat (dérive), pas une erreur
        )
        ligne = ecart_temperature(resultat.stdout)
        chiffre = re.search(r"écart\s+([\d.]+)", ligne)
        print(f"{etiquette:<12} {resultat.returncode:>4}  {chiffre.group(1) if chiffre else ligne}")

    print(f"\ndossier temporaire : {dossier}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

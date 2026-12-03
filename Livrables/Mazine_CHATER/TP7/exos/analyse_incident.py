"""Exercice 8 : enquête sur l'incident du 24-25 novembre.

`incident.jsonl` : 300 relevés, un toutes les 5 minutes, sur 24 h.
Le lendemain : « beaucoup d'alertes cette nuit ».

    python exos/analyse_incident.py

Le script compare le jour (avant 20 h) et la nuit, donne les moyennes heure par
heure, la part d'alertes, et lance la vraie commande `maintai.drift` sur le
fichier (fenêtre complète, puis 60 derniers relevés = 5 h).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

ICI = Path(__file__).resolve().parent
PROJET = ICI.parent
INCIDENT = ICI / "incident.jsonl"
DATA = PROJET / "data" / "sensors.csv"
COLONNES = ["temperature_c", "vibration_mm_s", "load_pct", "runtime_hours"]


def drift(fenetre: list[str], journal: Path) -> str:
    env = {**os.environ, "MAINTAI_DATA_PATH": str(DATA), "MAINTAI_LOG_DIR": str(journal.parent)}
    resultat = subprocess.run(
        [sys.executable, "-m", "maintai.drift", *fenetre],
        cwd=PROJET,
        env=env,
        capture_output=True,
        text=True,
        check=False,  # le code 1 est un résultat (dérive), pas une erreur du script
    )
    lignes = [l for l in resultat.stdout.splitlines() if l.strip()]
    return "\n".join(lignes) + f"\n(code de sortie {resultat.returncode})"


def main() -> int:
    if not DATA.exists():
        print("data/sensors.csv absent : génération...")
        subprocess.run(
            [sys.executable, "-m", "maintai.dataset"], cwd=PROJET, check=True
        )

    df = pd.read_json(INCIDENT, lines=True)
    df["time"] = pd.to_datetime(df["time"])

    jour = df[df["time"] < "2026-11-24 20:00"]
    nuit = df[df["time"] >= "2026-11-24 20:00"]

    print(f"{len(df)} relevés, de {df.time.min()} à {df.time.max()}")
    entete_jour = f"jour (n={len(jour)})"
    entete_nuit = f"nuit (n={len(nuit)})"
    print(f"\n{'variable':<16} {entete_jour:>14} {entete_nuit:>14} {'rapport':>9}")
    for colonne in [*COLONNES, "failure_probability"]:
        moyenne_jour = jour[colonne].mean()
        moyenne_nuit = nuit[colonne].mean()
        rapport = moyenne_nuit / moyenne_jour if moyenne_jour else float("nan")
        print(f"{colonne:<16} {moyenne_jour:>14.2f} {moyenne_nuit:>14.2f} {rapport:>9.2f}")

    print(f"\npart d'alertes : jour {jour.alert.mean():.0%}, nuit {nuit.alert.mean():.0%}")

    print("\nmoyennes heure par heure :")
    horaire = (
        df.set_index("time")
        .resample("1h")
        .agg(
            temperature_c=("temperature_c", "mean"),
            vibration_mm_s=("vibration_mm_s", "mean"),
            load_pct=("load_pct", "mean"),
            alertes=("alert", "mean"),
        )
        .round(2)
    )
    print(horaire.to_string())

    print("\ncorrélations sur la nuit (vibration / température / charge) :")
    print(nuit[["vibration_mm_s", "temperature_c", "load_pct"]].corr().round(2).to_string())

    ecarts = df["runtime_hours"].diff()
    print(
        f"\nruntime_hours : {ecarts.min():+.0f} à {ecarts.max():+.0f} entre deux relevés "
        f"de 5 minutes, {int((ecarts < 0).sum())} baisses : ce compteur ne se comporte pas "
        "comme un compteur d'heures."
    )

    dossier = Path(tempfile.mkdtemp(prefix="maintai_incident_"))
    journal = dossier / "predictions.jsonl"
    journal.write_text(INCIDENT.read_text(encoding="utf-8"), encoding="utf-8")

    print("\n=== python -m maintai.drift (tout le journal) ===")
    print(drift([], journal))
    print("=== python -m maintai.drift --last 60 (les 5 dernières heures) ===")
    print(drift(["--last", "60"], journal))
    return 0


if __name__ == "__main__":
    sys.exit(main())

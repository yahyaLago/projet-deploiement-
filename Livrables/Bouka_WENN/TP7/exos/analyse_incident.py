"""Exercice 8 : enquête sur « beaucoup d'alertes cette nuit » (exos/incident.jsonl).

Usage (depuis TP/TP7) : python exos/analyse_incident.py
"""
from pathlib import Path

import pandas as pd

from maintai.config import FEATURES

PATH = Path(__file__).resolve().parent / "incident.jsonl"


def main() -> None:
    df = pd.read_json(PATH, lines=True)
    df["time"] = pd.to_datetime(df["time"])
    print(f"{len(df)} relevés, du {df.time.min()} au {df.time.max()}, alertes : {df.alert.mean():.0%}\n")

    hourly = df.resample("1h", on="time").agg(
        {**{f: "mean" for f in FEATURES}, "failure_probability": "mean", "alert": "mean"}
    )
    hourly = hourly.rename(columns={"alert": "part_alertes"})
    with pd.option_context("display.width", 140, "display.float_format", "{:.2f}".format):
        print("Moyennes heure par heure (UTC) :")
        print(hourly[["temperature_c", "vibration_mm_s", "load_pct", "part_alertes"]].to_string())

    hour = df.time.dt.hour
    night = (hour >= 21) | (hour < 6)
    cols = FEATURES + ["failure_probability", "alert"]
    comp = pd.DataFrame({"jour": df.loc[~night, cols].mean(), "nuit": df.loc[night, cols].mean()})
    comp["rapport"] = comp.nuit / comp.jour
    print("\nJour (6 h – 21 h) contre nuit (21 h – 6 h) :")
    print(comp.round(3))

    print("\nCorrélations avec la vibration :")
    print(df[FEATURES + ["failure_probability"]].corr()["vibration_mm_s"].round(2))

    jumps = df.runtime_hours.diff()
    print(f"\nruntime_hours : {int((jumps < 0).sum())} baisses sur {len(df) - 1} intervalles, "
          f"saut médian {jumps.abs().median():.0f} h pour 5 minutes")


if __name__ == "__main__":
    main()

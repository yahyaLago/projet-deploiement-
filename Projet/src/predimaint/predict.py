"""Chargement du modele et prediction unitaire.

L'artefact est un seul fichier `model.joblib` qui contient tout : le modele,
le seuil de decision, l'ordre des variables, les metriques et les statistiques
de reference. Un seul fichier evite le piege « il manque model_info.json »
rencontre sur le TP precedent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib

from .explain import top_factors
from .features import reading_to_frame
from .schemas import SensorReading


class ModelNotLoaded(RuntimeError):
    """Levee quand l'API n'a pas de modele disponible."""


class Predictor:
    """Enveloppe autour du bundle joblib."""

    def __init__(self, bundle: dict[str, Any]) -> None:
        self.bundle = bundle
        self.model = bundle["model"]
        self.threshold = float(bundle["threshold"])

    @classmethod
    def load(cls, path: str | Path) -> Predictor:
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Modele introuvable : {path}")
        bundle = joblib.load(path)
        return cls(bundle)

    @property
    def info(self) -> dict[str, Any]:
        return {
            "version": self.bundle.get("version", "inconnue"),
            "threshold": self.threshold,
            "metrics": self.bundle.get("metrics", {}),
            "trained_at": self.bundle.get("trained_at", "inconnue"),
            "features": self.bundle.get("features", []),
        }

    def predict(self, reading: SensorReading) -> dict[str, Any]:
        """Renvoie la probabilite, la decision, le niveau d'alerte et les facteurs."""
        ligne = reading_to_frame(reading)
        probabilite = float(self.model.predict_proba(ligne)[0, 1])

        # Trois niveaux : sous la moitie du seuil, sous le seuil, au-dessus.
        if probabilite < self.threshold * 0.5:
            niveau = "low"
        elif probabilite < self.threshold:
            niveau = "medium"
        else:
            niveau = "high"

        return {
            "prediction": int(probabilite >= self.threshold),
            "failure_probability": round(probabilite, 4),
            "threshold": round(self.threshold, 4),
            "alert_level": niveau,
            "top_factors": top_factors(self.bundle, ligne),
            "model_version": self.bundle.get("version", "inconnue"),
        }

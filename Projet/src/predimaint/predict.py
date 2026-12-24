"""Chargement du modele et prediction unitaire.

L'artefact est un seul fichier `model.joblib` qui contient tout : le modele,
le seuil de decision, l'ordre des variables, les metriques et les statistiques
de reference. Un seul fichier evite le piege « il manque model_info.json »
rencontre sur le TP precedent.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import joblib

from .calibration import appliquer_calibrateur
from .explain import top_factors
from .features import reading_to_frame
from .schemas import SensorReading


def mode_probable(reading: SensorReading) -> str | None:
    """Deduit un mode de panne par regles physiques, pour orienter l'assistant.

    Ce n'est **pas** une sortie du modele : c'est une lecture des seuils
    constructeur, dans l'ordre de priorite du cahier des charges. Le modele
    donne le risque, ces regles donnent une piste de diagnostic.
    """
    ecart = reading.process_temperature_k - reading.air_temperature_k
    puissance = reading.torque_nm * reading.rotational_speed_rpm * (2 * math.pi / 60)

    if reading.tool_wear_min >= 200:
        return "TWF"
    if ecart < 8.6 and reading.rotational_speed_rpm < 1_380:
        return "HDF"
    if puissance < 3_500 or puissance > 9_000:
        return "PWF"
    if reading.tool_wear_min * reading.torque_nm > 11_000:
        return "OSF"
    return None


class ModelNotLoaded(RuntimeError):
    """Levee quand l'API n'a pas de modele disponible."""


class Predictor:
    """Enveloppe autour du bundle joblib."""

    def __init__(self, bundle: dict[str, Any]) -> None:
        self.bundle = bundle
        self.model = bundle["model"]
        self.threshold = float(bundle["threshold"])
        # Anciens bundles sans calibrateur : "none" laisse les probabilites brutes.
        self.calibration_method = bundle.get("calibration_method", "none")
        self.calibrator = bundle.get("calibrator")
        # En service on score une ligne a la fois : le pool de threads de
        # n_jobs=-1 coute plus cher que le calcul lui-meme (~88 ms contre
        # ~46 ms par requete sur le poste de mesure). On force le sequentiel
        # sans reentrainer : n_jobs ne change pas les arbres.
        if hasattr(self.model, "n_jobs"):
            self.model.n_jobs = 1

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
            "calibration": self.calibration_method,
        }

    def probabilites(self, X: Any) -> Any:
        """Probabilites calibrees pour un tableau de variables deja construit.

        Sert a `/predict` et a l'explication locale (`/explain`), pour que les
        deux routes appliquent exactement la meme calibration.
        """
        brute = self.model.predict_proba(X)[:, 1]
        return appliquer_calibrateur(self.calibrator, brute, self.calibration_method)

    def predict(self, reading: SensorReading) -> dict[str, Any]:
        """Renvoie la probabilite, la decision, le niveau d'alerte et les facteurs."""
        ligne = reading_to_frame(reading)
        probabilite = float(self.probabilites(ligne)[0])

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
            "likely_mode": mode_probable(reading),
            "top_factors": top_factors(self.bundle, ligne),
            "model_version": self.bundle.get("version", "inconnue"),
        }

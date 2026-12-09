"""Schemas Pydantic : le contrat d'entree et de sortie de l'API.

La validation est volontairement stricte :
- `extra="forbid"` : un champ inconnu est une erreur, pas un oubli silencieux ;
- bornes physiques larges : on rejette l'impossible (temperature negative,
  vitesse absurde) sans figer les seuils exacts du constructeur, qui peuvent
  varier d'une machine a l'autre.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SensorReading(BaseModel):
    """Un releve de capteurs pour un cycle machine."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "product_type": "M",
                "air_temperature_k": 298.1,
                "process_temperature_k": 308.6,
                "rotational_speed_rpm": 1551,
                "torque_nm": 42.8,
                "tool_wear_min": 0,
            }
        },
    )

    product_type: Literal["L", "M", "H"] = Field(
        default="M",
        description="Qualite du produit : L (bas), M (moyen), H (haut).",
    )
    air_temperature_k: float = Field(
        ..., ge=250, le=350, description="Temperature de l'air, en kelvins."
    )
    process_temperature_k: float = Field(
        ..., ge=250, le=400, description="Temperature du processus, en kelvins."
    )
    rotational_speed_rpm: float = Field(
        ..., ge=0, le=10_000, description="Vitesse de rotation, en tr/min."
    )
    torque_nm: float = Field(
        ..., ge=0, le=500, description="Couple, en newtons-metres."
    )
    tool_wear_min: float = Field(
        ..., ge=0, le=10_000, description="Usure de l'outil, en minutes."
    )


class FactorContribution(BaseModel):
    """Une variable qui a pese dans la decision, avec sa valeur."""

    feature: str
    value: float
    contribution: float = Field(
        ..., ge=0, description="Poids approximatif dans le score (0 a 1)."
    )


class PredictionResponse(BaseModel):
    """Reponse de `/predict`."""

    prediction: int = Field(..., description="1 = panne predite, 0 = pas de panne.")
    failure_probability: float = Field(..., ge=0, le=1)
    threshold: float = Field(..., ge=0, le=1, description="Seuil de decision applique.")
    alert_level: Literal["low", "medium", "high"]
    top_factors: list[FactorContribution]
    model_version: str


class HealthResponse(BaseModel):
    """Reponse de `/health` : lisible par une supervision."""

    status: Literal["ok"] = "ok"
    model_loaded: bool
    version: str


class ModelInfoResponse(BaseModel):
    """Metadonnees du modele charge (utile pour l'interface et le debug)."""

    version: str
    threshold: float
    metrics: dict[str, float]
    trained_at: str
    features: list[str]

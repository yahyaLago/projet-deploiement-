"""Schemas Pydantic : le contrat d'entree et de sortie de l'API.

La validation est volontairement stricte :
- `extra="forbid"` : un champ inconnu est une erreur, pas un oubli silencieux ;
- bornes physiques larges : on rejette l'impossible (temperature negative,
  vitesse absurde) sans figer les seuils exacts du constructeur, qui peuvent
  varier d'une machine a l'autre.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

FailureMode = Literal["TWF", "HDF", "PWF", "OSF", "RNF"]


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
    likely_mode: FailureMode | None = Field(
        default=None,
        description=(
            "Mode de panne probable, deduit par regles physiques. "
            "Sert a orienter l'assistant documentaire ; ce n'est pas une sortie du modele."
        ),
    )
    top_factors: list[FactorContribution]
    model_version: str


class ExplainContribution(BaseModel):
    """Effet local d'une variable sur la probabilite d'un releve (TP10)."""

    feature: str
    value: float = Field(..., description="Valeur observee de la variable.")
    contribution: float = Field(
        ...,
        description=(
            "Baisse de probabilite si la variable est remise a sa moyenne "
            "d'entrainement ; positif = la valeur pousse le risque a la hausse."
        ),
    )


class ExplainResponse(BaseModel):
    """Reponse de `/explain` : importance globale et effet local des variables."""

    method: str
    base_probability: float = Field(..., ge=0, le=1)
    failure_probability: float = Field(..., ge=0, le=1)
    additive: bool = Field(
        ...,
        description=(
            "Vrai si base + somme(contributions) retrouve la probabilite "
            "(modele lineaire)."
        ),
    )
    residual: float = Field(
        ...,
        description="Ecart entre la probabilite et base + somme(contributions).",
    )
    contributions: list[ExplainContribution]
    threshold: float = Field(..., ge=0, le=1)
    alert: bool
    alert_level: Literal["low", "medium", "high"]
    model_version: str
    global_importance: dict[str, float]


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
    calibration: str = "none"


class AssistantQuery(BaseModel):
    """Question posee a l'assistant documentaire."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Question en langage naturel (symptome, mode de panne, procedure).",
    )
    failure_mode: FailureMode | None = Field(
        default=None,
        description="Restreint la recherche a la fiche de ce mode de panne.",
    )
    use_llm: bool = Field(
        default=True,
        description=(
            "Demande une reponse redigee au LLM local (Ollama) si disponible ; "
            "sinon, ou en cas d'echec, l'extrait source est renvoye."
        ),
    )


class AssistantSource(BaseModel):
    """Un passage retrouve, avec sa source explicite."""

    document: str
    section: str
    mode: str
    extrait: str
    score: float
    acces: str = "tous"


class AssistantResponse(BaseModel):
    """Reponse sourcee de l'assistant."""

    answer: str
    sources: list[AssistantSource]
    mode: str | None = None
    generated: bool = False
    refused: bool = False
    role: str = "technicien"
    retrieval: str = "tfidf"


class GeneratedAnswer(BaseModel):
    """Ce que le LLM local doit rendre pour /assistant : texte + sources citees."""

    answer: str = Field(min_length=1, max_length=1000)
    sources: list[str]


class IncidentMessage(BaseModel):
    """Message libre d'un technicien a transformer en incident structure."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="Description libre de l'incident par le technicien.",
    )


class ReindexResponse(BaseModel):
    """Resultat de la reconstruction du corpus (route admin)."""

    passages: int
    phrases_retirees: list[dict[str, str]]
    index_semantique: bool
    morceaux_semantiques: int = 0
    erreur: str | None = None


class StatsResponse(BaseModel):
    """Compteurs de requetes depuis le demarrage (supervision TP7)."""

    requests: int
    errors: int
    mean_latency_ms: float
    max_latency_ms: float
    by_status: dict[str, int]


class DriftFeature(BaseModel):
    """Ecart de moyenne d'une variable, en ecarts-types de l'entrainement."""

    shift: float
    drift: bool


class DriftResponse(BaseModel):
    """Rapport de derive des entrees (TP7)."""

    n_releves: int
    suffisant: bool
    limit: float
    derive: bool
    features: dict[str, DriftFeature]


class DatasetColumnStats(BaseModel):
    """Statistiques simples d'une colonne numerique."""

    mean: float
    min: float
    max: float


class DatasetSummaryResponse(BaseModel):
    """Apercu du jeu de donnees pour l'onglet Donnees (TP3)."""

    rows: int
    failure_rate: float
    numeric: dict[str, DatasetColumnStats]
    sample: list[dict[str, Any]]

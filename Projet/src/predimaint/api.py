"""API FastAPI du service de prediction de panne.

Endpoints :
- `GET  /health`  : etat du service et chargement du modele (public) ;
- `POST /predict` : score de panne (cle `X-API-Key` obligatoire) ;
- `GET  /model`   : metadonnees du modele charge (public).

L'API demarre meme sans modele : `/health` reste observable et `/predict`
repond 503 avec un message actionnable. C'est plus facile a diagnostiquer
qu'un conteneur qui refuse de demarrer.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, status

from .config import get_settings
from .predict import Predictor
from .schemas import (
    HealthResponse,
    ModelInfoResponse,
    PredictionResponse,
    SensorReading,
)
from .security import verify_api_key

logger = logging.getLogger("predimaint.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Charge le modele au demarrage, sans faire tomber le service s'il manque."""
    settings = get_settings()
    app.state.predictor = None

    if not settings.api_key:
        logger.warning(
            "PREDIMAINT_API_KEY absente : /predict repondra 500 tant que la cle "
            "n'est pas configuree."
        )

    try:
        app.state.predictor = Predictor.load(settings.model_path)
        logger.info("Modele charge depuis %s", settings.model_path)
    except FileNotFoundError:
        logger.warning(
            "Modele introuvable (%s) : /predict repondra 503. "
            "Lancez python -m predimaint.train.",
            settings.model_path,
        )

    yield


app = FastAPI(
    title="PrediMaint - Prediction de panne de machines",
    description=(
        "API de scoring de risque de panne sur un cycle machine. "
        "Le score est une aide a la decision : aucun arret n'est declenche "
        "automatiquement."
    ),
    version=get_settings().version,
    lifespan=lifespan,
)


def _predictor(request: Request) -> Predictor:
    """Recupere le modele charge, ou leve 503 avec une consigne claire."""
    predictor = request.app.state.predictor
    if predictor is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Modele non charge. Lancez python -m predimaint.train, "
                "puis redemarrez l'API."
            ),
        )
    return predictor


@app.get("/health", response_model=HealthResponse, tags=["supervision"])
def health(request: Request) -> HealthResponse:
    """Etat du service : utilise par Docker et par la supervision."""
    predictor = getattr(request.app.state, "predictor", None)
    return HealthResponse(
        model_loaded=predictor is not None,
        version=get_settings().version,
    )


@app.post(
    "/predict",
    response_model=PredictionResponse,
    tags=["prediction"],
    dependencies=[Depends(verify_api_key)],
)
def predict(reading: SensorReading, request: Request) -> PredictionResponse:
    """Score de panne pour un releve de capteurs."""
    predictor = _predictor(request)
    return PredictionResponse(**predictor.predict(reading))


@app.get("/model", response_model=ModelInfoResponse, tags=["supervision"])
def model_info(request: Request) -> ModelInfoResponse:
    """Metadonnees du modele : seuil, metriques, date d'entrainement."""
    predictor = _predictor(request)
    return ModelInfoResponse(**predictor.info)

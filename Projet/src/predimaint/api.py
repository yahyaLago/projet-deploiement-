"""API FastAPI du service de prediction de panne et de l'assistant documentaire.

Endpoints :
- `GET  /`                    : carte du service (public) ;
- `GET  /health`              : etat du service et chargement du modele (public) ;
- `GET  /me`                  : identite et role de la cle fournie (401 si invalide) ;
- `GET  /stats`               : compteurs de requetes depuis le demarrage (public) ;
- `GET  /model`               : metadonnees du modele charge (public) ;
- `GET  /dataset/summary`     : apercu du jeu de donnees (onglet Donnees) ;
- `GET  /drift`               : derive des entrees par rapport a l'entrainement ;
- `POST /predict`             : score de panne (cle `X-API-Key` obligatoire) ;
- `POST /explain`             : importance globale + effet local des variables (TP10) ;
- `POST /assistant`           : reponse sourcee sur les fiches, filtree par role ;
- `POST /assistant/reindex`   : recharge les fiches et l'index (cle admin, 403 sinon) ;
- `POST /incident`            : message libre -> incident structure par le LLM local.

Les routes protegees exigent `X-API-Key` ; le nom de l'utilisateur associe et
son quota par minute (`PREDIMAINT_RATE_LIMIT`) sont verifies avant la route
(401 si cle invalide, 429 avec `Retry-After` si quota depasse).

L'API demarre meme sans modele ou sans Ollama : `/health` reste observable et
les routes concernees repondent 503 avec un message actionnable. C'est plus
facile a diagnostiquer qu'un conteneur qui refuse de demarrer.
"""

from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .data import load_ai4i
from .drift import analyser_derive
from .explain import contributions_locales, importance_globale
from .features import FEATURES, reading_to_frame
from .llm import (
    LLM,
    Incident,
    LLMError,
    extraire_incident,
    ollama_answer,
    ollama_incident,
)
from .monitoring import RequestStats, log_prediction, logger
from .predict import Predictor
from .rag import Assistant
from .rag_index import (
    Embedder,
    EmbeddingError,
    SemanticIndex,
    construire_index,
    ollama_embed,
)
from .schemas import (
    AssistantQuery,
    AssistantResponse,
    DatasetColumnStats,
    DatasetSummaryResponse,
    DriftResponse,
    ExplainResponse,
    HealthResponse,
    IncidentMessage,
    ModelInfoResponse,
    PredictionResponse,
    ReindexResponse,
    SensorReading,
    StatsResponse,
)
from .security import (
    Utilisateur,
    require_admin,
    require_api_key,
    utilisateur_courant,
)

stats = RequestStats()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Charge le modele et l'assistant au demarrage, sans faire tomber le service."""
    settings = get_settings()
    app.state.predictor = None
    app.state.assistant = None

    if not settings.api_keys:
        logger.warning(
            "Aucune cle API configuree : les routes protegees repondront 500 "
            "tant que PREDIMAINT_API_KEY ou PREDIMAINT_API_KEYS n'est pas definie."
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

    try:
        # L'index semantique est optionnel : sans lui, la recherche TF-IDF
        # hors ligne prend le relais. Aucun appel reseau n'est fait ici.
        semantic = None
        embedder = None
        try:
            semantic = SemanticIndex.charger(settings.index_dir)
            embedder = ollama_embed
            logger.info("Index semantique charge : %d morceaux", len(semantic.morceaux))
        except FileNotFoundError:
            logger.info(
                "Pas d'index semantique dans %s : recherche TF-IDF hors ligne.",
                settings.index_dir,
            )
        app.state.assistant = Assistant(
            settings.docs_dir, semantic=semantic, embedder=embedder
        )
        logger.info(
            "Assistant documentaire : %d passages (%s), %d phrase(s) retiree(s)",
            len(app.state.assistant.passages),
            app.state.assistant.retrieval,
            len(app.state.assistant.phrases_retirees),
        )
    except FileNotFoundError:
        logger.warning(
            "Fiches introuvables (%s) : /assistant repondra 503.",
            settings.docs_dir,
        )

    yield


# Dependances remplacables dans les tests (faux LLM, faux embeddings) : les
# tests n'ont ainsi besoin ni d'Ollama ni du reseau.
def get_generator() -> LLM | None:
    """Redaction de reponse par Ollama, ou None si le LLM local est desactive."""
    if not get_settings().llm_enabled:
        return None
    return ollama_answer


def get_incident_llm() -> LLM | None:
    """Extraction d'incident par Ollama, ou None si le LLM local est desactive."""
    if not get_settings().llm_enabled:
        return None
    return ollama_incident


def get_embedder() -> Embedder:
    """Modele d'embedding utilise pour construire l'index semantique."""
    return ollama_embed


Role = Annotated[str, Depends(require_api_key)]
Admin = Annotated[str, Depends(require_admin)]
Generator = Annotated[LLM | None, Depends(get_generator)]
IncidentLlm = Annotated[LLM | None, Depends(get_incident_llm)]
Embed = Annotated[Embedder, Depends(get_embedder)]

_origines = get_settings().cors_origins
app = FastAPI(
    title="PrediMaint - Prediction de panne de machines",
    description=(
        "API de scoring de risque de panne sur un cycle machine, avec assistant "
        "documentaire source. Le score est une aide a la decision : aucun arret "
        "n'est declenche automatiquement."
    ),
    version=get_settings().version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(_origines),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Chaque requete : une ligne dans le journal et un passage dans les compteurs."""
    debut = time.perf_counter()
    response = await call_next(request)
    ms = (time.perf_counter() - debut) * 1000
    stats.record(response.status_code, ms)
    utilisateur = getattr(request.state, "utilisateur", None)
    suffixe = f" user={utilisateur}" if utilisateur else ""
    logger.info(
        "%s %s %d %.1f ms%s",
        request.method,
        request.url.path,
        response.status_code,
        ms,
        suffixe,
    )
    return response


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


@app.get("/", tags=["supervision"])
def racine() -> dict:
    """Carte du service : utile pour un humain qui ouvre l'URL de l'API."""
    settings = get_settings()
    return {
        "service": "PrediMaint",
        "version": settings.version,
        "documentation": "/docs",
        "endpoints": [
            "/health",
            "/me",
            "/stats",
            "/model",
            "/dataset/summary",
            "/drift",
            "/predict",
            "/explain",
            "/assistant",
            "/assistant/reindex",
            "/incident",
        ],
    }


@app.get("/health", response_model=HealthResponse, tags=["supervision"])
def health(request: Request) -> HealthResponse:
    """Etat du service : utilise par Docker et par la supervision."""
    predictor = getattr(request.app.state, "predictor", None)
    return HealthResponse(
        model_loaded=predictor is not None,
        version=get_settings().version,
    )


@app.get("/me", tags=["supervision"])
def me(utilisateur: Annotated[Utilisateur, Depends(utilisateur_courant)]) -> dict[str, str]:
    """Identite et role associes a la cle, pour afficher les droits dans l'interface."""
    return {"nom": utilisateur.nom, "role": utilisateur.role}


@app.get("/stats", response_model=StatsResponse, tags=["supervision"])
def get_stats() -> StatsResponse:
    """Compteurs depuis le demarrage : nombre de requetes, erreurs 5xx, duree."""
    return StatsResponse(**stats.summary())


@app.post(
    "/predict",
    response_model=PredictionResponse,
    tags=["prediction"],
)
def predict(
    reading: SensorReading, request: Request, role: Role
) -> PredictionResponse:
    """Score de panne pour un releve de capteurs ; journalise pour la derive."""
    del role  # technicien ou admin : les deux sont autorises
    predictor = _predictor(request)
    resultat = predictor.predict(reading)
    try:
        log_prediction(get_settings().predictions_log, reading.model_dump(), resultat)
    except OSError as err:
        # Le journal alimente la derive ; s'il est inaccessible (volume en
        # lecture seule, disque plein), la prediction reste servie.
        logger.warning("Journal des predictions inaccessible : %s", err)
    return PredictionResponse(**resultat)


@app.post(
    "/explain",
    response_model=ExplainResponse,
    tags=["prediction"],
)
def explain(
    reading: SensorReading, request: Request, role: Role
) -> ExplainResponse:
    """Explique le score d'un releve : importance globale et effet local.

    Le modele est une foret : les contributions sont des variations de
    probabilite par rapport au releve moyen, pas une decomposition additive
    exacte ; `residual` mesure ce qui manque a la somme.
    """
    del role  # technicien ou admin : les deux sont autorises
    predictor = _predictor(request)
    features = predictor.bundle.get("features", FEATURES)
    reference = predictor.bundle.get("reference", {}).get("mean", {})
    ligne = reading_to_frame(reading)
    detail = contributions_locales(predictor.probabilites, features, ligne, reference)
    resultat = predictor.predict(reading)
    # Meme probabilite que /predict : on reprend la valeur arrondie de predict.
    detail["failure_probability"] = resultat["failure_probability"]
    return ExplainResponse(
        **detail,
        threshold=resultat["threshold"],
        alert=bool(resultat["prediction"]),
        alert_level=resultat["alert_level"],
        model_version=resultat["model_version"],
        global_importance=importance_globale(predictor.model, features),
    )


@app.get("/model", response_model=ModelInfoResponse, tags=["supervision"])
def model_info(request: Request) -> ModelInfoResponse:
    """Metadonnees du modele : seuil, metriques, date d'entrainement."""
    predictor = _predictor(request)
    return ModelInfoResponse(**predictor.info)


@app.get(
    "/dataset/summary",
    response_model=DatasetSummaryResponse,
    tags=["supervision"],
)
def dataset_summary() -> DatasetSummaryResponse:
    """Apercu du jeu AI4I local (onglet Donnees) ; 503 s'il n'est pas telecharge."""
    settings = get_settings()
    try:
        df = load_ai4i(settings.data_path)
    except FileNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Jeu de donnees introuvable. Lancez python scripts/download_data.py."
            ),
        ) from err

    colonnes = [
        "air_temperature_k",
        "process_temperature_k",
        "rotational_speed_rpm",
        "torque_nm",
        "tool_wear_min",
    ]
    numeric = {
        colonne: DatasetColumnStats(
            mean=round(float(df[colonne].mean()), 3),
            min=round(float(df[colonne].min()), 3),
            max=round(float(df[colonne].max()), 3),
        )
        for colonne in colonnes
    }
    echantillon = json.loads(df.head(5).to_json(orient="records"))
    return DatasetSummaryResponse(
        rows=int(len(df)),
        failure_rate=round(float(df["machine_failure"].mean()), 4),
        numeric=numeric,
        sample=echantillon,
    )


@app.get("/drift", response_model=DriftResponse, tags=["supervision"])
def drift(request: Request, last: int | None = None) -> DriftResponse:
    """Derive des entrees recues par rapport aux statistiques d'entrainement."""
    predictor = _predictor(request)
    settings = get_settings()
    rapport = analyser_derive(
        predictor.bundle.get("reference", {}),
        settings.predictions_log,
        last=last,
    )
    return DriftResponse(**rapport)


@app.post(
    "/assistant",
    response_model=AssistantResponse,
    tags=["assistant"],
)
def assistant(
    query: AssistantQuery,
    request: Request,
    role: Role,
    generator: Generator,
) -> AssistantResponse:
    """Retrouve la procedure adaptee, avec sa source, selon le role de la cle.

    Recherche TF-IDF ou semantique (si index construit), puis redaction
    optionnelle par le LLM local. Les sources sont verifiees ; sans source
    assez proche ou en cas de citation inventee, la reponse est un refus.
    """
    assistant_ = request.app.state.assistant
    if assistant_ is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Assistant documentaire indisponible : fiches non chargees.",
        )
    resultat = assistant_.answer(
        query.question,
        mode=query.failure_mode,
        role=role,
        generator=generator if query.use_llm else None,
        use_generation=query.use_llm,
    )
    return AssistantResponse(**resultat)


@app.post(
    "/assistant/reindex",
    response_model=ReindexResponse,
    tags=["assistant"],
)
def reindex(request: Request, embedder: Embed, admin: Admin) -> ReindexResponse:
    """Recharge les fiches et reconstruit l'index (reserve a l'administrateur)."""
    del admin  # la dependance require_admin a deja verifie le role (403 sinon)
    settings = get_settings()
    try:
        assistant_ = Assistant(settings.docs_dir)
    except FileNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Fiches introuvables : impossible de reindexer.",
        ) from err

    reponse = ReindexResponse(
        passages=len(assistant_.passages),
        phrases_retirees=assistant_.phrases_retirees,
        index_semantique=False,
    )
    try:
        semantic = construire_index(settings.docs_dir, embedder)
        semantic.enregistrer(settings.index_dir)
        assistant_.semantic = semantic
        assistant_.embedder = embedder
        reponse.index_semantique = True
        reponse.morceaux_semantiques = len(semantic.morceaux)
    except (EmbeddingError, OSError, ValueError) as err:
        # Le rechargement lexical a reussi ; l'index semantique reste celui
        # d'avant (ou absent) et l'erreur est rendue a l'admin.
        reponse.erreur = str(err)

    request.app.state.assistant = assistant_
    return reponse


@app.post(
    "/incident",
    response_model=Incident,
    tags=["assistant"],
)
def incident(body: IncidentMessage, role: Role, llm: IncidentLlm) -> Incident:
    """Transforme le message libre d'un technicien en incident verifie (LLM local)."""
    del role  # technicien ou admin : les deux peuvent declarer un incident
    if llm is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "LLM local desactive (PREDIMAINT_LLM_ENABLED=0) ou indisponible. "
                "Activez Ollama pour /incident."
            ),
        )
    try:
        return extraire_incident(body.message, llm)
    except LLMError as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"LLM local injoignable ou reponse invalide : {err}",
        ) from err
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(err),
        ) from err

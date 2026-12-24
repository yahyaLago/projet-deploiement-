# Compte rendu · TP10 : mesurer, expliquer, livrer (MaintAI 1.0.0)

**Groupe :** G1 5IADATA Moulay Youssef  ·  **Membres :** Wenn Bouka  ·  **Date :** 24/12/2026

---

## 1. Mise en place (dans `Livrables/Bouka_WENN/TP10`)

Je suis reparti de mon TP9 (`Livrables/Bouka_WENN/TP09`, copié sans modèle, données ni `.env`), puis j'ai ajouté les
cinq fichiers de tests du TP10 utilisés par le groupe : `test_evaluation.py`, `test_explain.py`, `test_explain_api.py`,
`test_comportement.py` et `test_model_card.py`. Je n'ai pas pu lancer l'archive du starter : je n'ai donc pas de compte
initial des échecs à donner.

```
python -m maintai.dataset     # 5 000 relevés, taux de panne 13,6 %
python -m maintai.train
python -m pytest
```

Comme au TP9, le `ci.yml` de la racine est commun au groupe : j'y ai ajouté un job `tp10-wenn`, qui travaille dans mon
dossier et lance aussi `python -m maintai.evaluation`, `python -m maintai.explain` et `docker build`.

## 2. Sprint 1 : le seuil choisi par le coût

**Prédiction.** *Pas de prédiction : les résultats du groupe étaient déjà connus quand j'ai fait cette partie.*
Le raisonnement attendu : avec une panne ratée 6,7 fois plus chère qu'une fausse alerte, le seuil doit baisser.
Alerter vaut la peine dès que p × 10 000 > (1 − p) × 1 500, soit p > 0,130.

**Mesure** (`python -m maintai.evaluation`) :

```
Jeu de test : 1000 relevés, 136 pannes

seuil  rappel  précision  F1     FN   FP   coût (DH)
0.05   0.971   0.366      0.531    4  229    383 500
0.10   0.919   0.434      0.590   11  163    354 500
0.15   0.875   0.500      0.636   17  119    348 500
0.20   0.838   0.543      0.659   22   96    364 000
0.25   0.794   0.581      0.671   28   78    397 000
0.30   0.750   0.622      0.680   34   62    433 000
0.35   0.721   0.649      0.683   38   53    459 500
0.40   0.684   0.664      0.674   43   47    500 500
0.45   0.640   0.702      0.669   49   37    545 500
0.50   0.574   0.736      0.645   58   28    622 000
0.55   0.529   0.766      0.626   64   22    673 000
0.60   0.478   0.783      0.594   71   18    737 000
0.65   0.456   0.805      0.582   74   15    762 500
0.70   0.404   0.846      0.547   81   10    825 000
0.75   0.360   0.907      0.516   87    5    877 500
0.80   0.272   0.902      0.418   99    4    996 000
0.85   0.243   0.943      0.386  103    2  1 033 000
0.90   0.162   0.957      0.277  114    1  1 141 500
0.95   0.096   1.000      0.174  123    0  1 230 000

Seuil théorique      : 0.130
Seuil le moins cher  : 0.15 (348 500 DH)
Seuil du meilleur F1 : 0.35 (459 500 DH)
Ancien seuil 0.30    : 433 000 DH
Seuil actuel (0.15) : 348 500 DH
```

| Option | Rappel | Précision | F1 | FN | FP | Coût (DH) |
|---|---|---|---|---|---|---|
| Ancien seuil 0,30 | 0,750 | 0,622 | 0,680 | 34 | 62 | 433 000 |
| Meilleur F1 : 0,35 | 0,721 | 0,649 | 0,683 | 38 | 53 | 459 500 |
| **Le moins cher : 0,15** | **0,875** | **0,500** | **0,636** | **17** | **119** | **348 500** |

Le meilleur F1 n'est pas le moins cher : le F1 compte une panne ratée et une fausse alerte comme deux erreurs du même
poids. Passer de 0,35 à 0,15 évite 21 pannes (210 000 DH) contre 66 fausses alertes de plus (99 000 DH) : 111 000 DH
gagnés. Par rapport à l'ancien seuil 0,30, l'économie est de 84 500 DH. Le minimum est plat : 0,10 ne coûte que
6 000 DH de plus. Le prix à payer : une alerte sur deux est fausse.

J'ai mis `MAINTAI_THRESHOLD = "0.15"` dans `maintai/config.py`, puis réentraîné : `models/metrics.json` donne
`"threshold": 0.15`, rappel 0,875, précision 0,500. Décision écrite dans `docs/adr/009-seuil-par-le-cout.md`.

Mes fonctions de `maintai/evaluation.py` :

```python
def matrice_confusion(y_vrai, proba, seuil: float) -> dict[str, int]:
    """Les quatre cas ; on alerte quand la probabilité atteint le seuil."""
    vrai = np.asarray(y_vrai).astype(bool)
    alerte = np.asarray(proba) >= seuil
    return {
        "vp": int(np.sum(alerte & vrai)),
        "fp": int(np.sum(alerte & ~vrai)),
        "fn": int(np.sum(~alerte & vrai)),
        "vn": int(np.sum(~alerte & ~vrai)),
    }


def metriques(y_vrai, proba, seuil: float) -> dict[str, float]:
    """Rappel, précision et F1 au seuil, arrondis à 3 décimales."""
    c = matrice_confusion(y_vrai, proba, seuil)
    rappel = _ratio(c["vp"], c["vp"] + c["fn"])
    precision = _ratio(c["vp"], c["vp"] + c["fp"])
    f1 = _ratio(2 * precision * rappel, precision + rappel)
    return {"rappel": round(rappel, 3), "precision": round(precision, 3), "f1": round(f1, 3)}


def cout(y_vrai, proba, seuil: float, cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE) -> float:
    """Ce que les erreurs coûtent à l'atelier : FN × coût d'une panne + FP × coût d'une fausse alerte."""
    c = matrice_confusion(y_vrai, proba, seuil)
    return c["fn"] * cout_panne + c["fp"] * cout_alerte


def seuil_theorique(cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE) -> float:
    """Alerter vaut la peine si p × coût panne > (1 − p) × coût alerte, donc si p > alerte / (alerte + panne)."""
    return round(cout_alerte / (cout_alerte + cout_panne), 3)


def meilleur_seuil(y_vrai, proba, cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE,
                   seuils=SEUILS) -> float:
    """Le seuil le moins cher ; à coût égal, le plus haut (moins d'alertes pour le même prix)."""
    return float(min(seuils, key=lambda s: (cout(y_vrai, proba, s, cout_panne, cout_alerte), -s)))
```

J'ai écrit `matrice_confusion` avec des masques numpy plutôt qu'une boucle : une seule passe sur les 1 000 relevés pour
chaque seuil.

## 3. Sprint 2 : expliquer une alerte

**Prédiction.** *Pas de prédiction, pour la même raison.* D'après la règle de `maintai/dataset.py`, la vibration a le plus
fort poids une fois rapportée à sa dispersion, puis la température.

**Mesure** (`python -m maintai.explain`) :

```
Importance globale (coefficients standardisés) :
  vibration_mm_s   +2.164
  temperature_c    +1.370
  load_pct         +1.248
  runtime_hours    +0.718

Relevé {'temperature_c': 72.5, 'vibration_mm_s': 6.1, 'load_pct': 85.0, 'runtime_hours': 15000}
  base             -3.728
  vibration_mm_s   +3.125   (valeur 6.1, standardisée +1.444)
  temperature_c    +1.733   (valeur 72.5, standardisée +1.265)
  load_pct         +1.313   (valeur 85.0, standardisée +1.052)
  runtime_hours    +0.619   (valeur 15000.0, standardisée +0.862)
  logit            +3.062  ->  probabilité 0.9553
```

Vérification à la main : −3,728 + 3,125 + 1,733 + 1,313 + 0,619 = 3,062, et 1 / (1 + e^−3,062) = 0,9553.

Mes fonctions de `maintai/explain.py` et la route `POST /v1/explain` :

```python
def importance_globale(model) -> list[tuple[str, float]]:
    """Le coefficient standardisé de chaque variable, dans l'ordre de FEATURES."""
    return [(f, round(float(c), 3)) for f, c in zip(FEATURES, model.named_steps["clf"].coef_[0], strict=True)]


def contributions(model, reading: dict) -> dict:
    """base + somme des contributions = logit ; contributions triées par |valeur| décroissante."""
    z = model.named_steps["scale"].transform(pd.DataFrame([reading])[FEATURES])[0]   # même ordre qu'à l'entraînement
    coef = model.named_steps["clf"].coef_[0]
    base = float(model.named_steps["clf"].intercept_[0])
    termes = coef * z
    logit = base + float(np.sum(termes))
    detail = [{"feature": f, "valeur": round(float(reading[f]), 3), "standardisee": round(float(zi), 3),
               "contribution": round(float(t), 3)} for f, zi, t in zip(FEATURES, z, termes, strict=True)]
    detail.sort(key=lambda d: abs(d["contribution"]), reverse=True)
    return {"base": round(base, 3), "contributions": detail, "logit": round(logit, 3),
            "failure_probability": round(1 / (1 + math.exp(-logit)), 4)}
```

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Le modèle est chargé une seule fois, au démarrage, et non à chaque requête
    try:
        state["predictor"] = Predictor.load(get_settings())
    except FileNotFoundError:
        state["predictor"] = None  # l'API démarre quand même ; /health le signale
    try:
        state["index"] = Index.charger(get_settings().index_dir)   # TP9 : l'index aussi, une fois
    except FileNotFoundError:
        state["index"] = None
    yield
    state.clear()


app = FastAPI(
    title="MaintAI API",
    version=__version__,
    description="Prédiction de panne à partir de relevés de capteurs.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)



@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Chaque requête : une ligne dans le journal et un passage dans les compteurs."""
    start = time.perf_counter()
    response = await call_next(request)
    ms = (time.perf_counter() - start) * 1000
    stats.record(response.status_code, ms)
    logger.info("%s %s %d %.1f ms", request.method, request.url.path, response.status_code, ms)
    return response


router = APIRouter(prefix="/v1", dependencies=[Depends(require_api_key)])


# TP9 : les modèles derrière des fonctions ; les tests les remplacent par des faux (dependency_overrides)
def get_embed() -> Embedder:
    return ollama_embed


def get_llm_reponse() -> LLM:
    return ollama_reponse


def get_llm_incident() -> LLM:
    return ollama_incident


Role = Annotated[str, Depends(require_api_key)]                  # « technicien » ou « admin »
Embed = Annotated[Embedder, Depends(get_embed)]
LlmReponse = Annotated[LLM, Depends(get_llm_reponse)]
LlmIncident = Annotated[LLM, Depends(get_llm_incident)]


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok", model_loaded=state.get("predictor") is not None)


@app.get("/stats")
def get_stats() -> dict:
    """Compteurs depuis le démarrage : nombre de requêtes, erreurs 5xx, durée moyenne."""
    return stats.summary()


@router.post("/predict", response_model=PredictionOut)
def predict(reading: SensorReading) -> PredictionOut:
    predictor = state.get("predictor")
    if predictor is None:
        raise HTTPException(
            status_code=503,
            detail="Modèle non chargé : lancez python -m maintai.train puis redémarrez l'API",
        )
    result = predictor.predict(reading.model_dump())
    log_prediction(get_settings().predictions_log, reading.model_dump(), result)
    return PredictionOut(**result)


@router.post("/explain", response_model=ExplicationOut)
def explain(reading: SensorReading) -> ExplicationOut:
    """TP10 : pourquoi ce relevé déclenche (ou non) une alerte, variable par variable."""
    predictor = state.get("predictor")
    if predictor is None:                     # même règle que /predict
        raise HTTPException(
            status_code=503,
            detail="Modèle non chargé : lancez python -m maintai.train puis redémarrez l'API",
        )
    releve = reading.model_dump()
    prediction = predictor.predict(releve)    # seuil et version : ceux du modèle chargé
    return ExplicationOut(**contributions(predictor.model, releve), threshold=prediction["threshold"],
                          alert=prediction["alert"], model_version=prediction["model_version"])
```

Appels réels sur l'API (`uvicorn`, relevé 72,5 °C / 6,1 mm/s / 85 % / 15 000 h) :

| Requête | Clé | Code | Résultat |
|---|---|---|---|
| `POST /v1/predict` | technicien | 200 | probabilité 0,9553, alerte, seuil 0,15 |
| `POST /v1/explain` | technicien | 200 | base −3,728, vibration +3,125, température +1,733, charge +1,313, heures +0,619 ; probabilité 0,9553 |
| `POST /v1/explain` | aucune | 401 | clé absente |
| `POST /v1/explain` (vibration 99 mm/s) | technicien | 422 | hors des bornes de `SensorReading` |

`/v1/explain` et `/v1/predict` donnent la même probabilité : le relevé est remis dans l'ordre de `FEATURES` et standardisé
par le `scale` du modèle lui-même.

**La phrase pour le chef d'équipe :** « La machine est signalée : 96 % de risque, pour un seuil de 15 %. C'est d'abord la
vibration (6,1 mm/s) qui fait monter le score, puis la température et la charge. C'est ce que le modèle a appris, pas un
diagnostic : il faut aller vérifier la machine. »

## 4. Sprint 3 : tester le comportement, documenter, livrer

`tests/test_comportement.py` (7 tests) :
- **direction** : augmenter chacune des 4 variables augmente la probabilité (4 tests) ;
- **invariance** : l'ordre des champs du relevé ne change pas la probabilité ;
- **machine très usée** (85 °C, 9 mm/s, 95 %, 19 000 h) : au-dessus du seuil, alerte ;
- **qualité minimale** : au seuil choisi, rappel ≥ 0,85. Ce test échoue avec l'ancien seuil 0,30 (rappel 0,750).

`docs/model_card.md` : usage, données, performances aux trois seuils, explications, ce que le modèle ne sait pas faire,
limites. `tests/test_model_card.py` (5 tests) vérifie qu'elle donne le seuil et la version du code, les coûts, les limites,
sans « TODO ». J'y ai ajouté une limite : le seuil a été choisi sur le jeu de test qui sert aussi à le mesurer, donc le coût
de 348 500 DH est un peu optimiste.

Version : `__version__ = "1.0.0"` dans `maintai/__init__.py` (lue par `pyproject.toml`), puis `pip install -e .`.

Classement des tests par niveau :

| Niveau | Fichiers | Tests |
|---|---|---|
| Données | `test_data.py` | 3 |
| Modèle | `test_train.py` (3), `test_evaluation.py` (9), `test_explain.py` (5), `test_comportement.py` (7) | 24 |
| API | `test_api.py` (7), `test_security.py` (5), `test_monitoring.py` (6), `test_explain_api.py` (5), `test_assistant_api.py` (10) | 33 |
| Client et interface | `test_client.py` (3), `test_cli.py` (2), `test_ui.py` (3) | 8 |
| RAG et LLM | `test_rag.py` (13), `test_llm.py` (10), `test_answer.py` (8), `test_securite_rag.py` (10) | 41 |
| Livraison | `test_ci.py` (6), `test_docker.py` (6), `test_package.py` (2), `test_tracking.py` (5), `test_model_card.py` (5) | 24 |
| **Total** | 22 fichiers | **133** |

## 5. Le rendu Git

- Branche : `tp10-wenn-bouka`
- Vérifications locales : `ruff check maintai tests ui scripts` OK ; `python -m maintai.evaluation` et
  `python -m maintai.explain` OK ; `python -m pytest` → `133 passed`
- Commit, pull request, état de la CI : *(à compléter)*
- Tag : le groupe a déjà posé `v1.0.0` sur `main` ; je n'en crée pas un second.

## 6. Ticket de sortie

1. **Pourquoi l'exactitude de MaintAI (0,864) ne prouve-t-elle rien ?**
   Un modèle qui ne prédit jamais de panne a la même exactitude, 0,864, avec un rappel de 0 : 86,4 % des relevés sont
   sans panne. Ce sont le rappel (0,875) et le coût qui montrent ce que le modèle apporte.
2. **Pourquoi le seuil du meilleur F1 n'est-il pas le moins cher ?**
   Le F1 donne le même poids aux deux erreurs, alors qu'une panne ratée coûte 10 000 DH et une fausse alerte 1 500 DH.
   À 0,35, on rate 38 pannes (459 500 DH) ; à 0,15, 17 pannes (348 500 DH).
3. **Base + contributions = logit : que vérifie ce calcul, et que ne dit-il pas sur la machine ?**
   Il prouve que l'explication est exacte : elle redonne la probabilité de `/v1/predict`. Il dit pourquoi le **modèle**
   a donné ce score, pas pourquoi la **machine** va casser, ni quel organe.
4. **Ce qui reste flou :** les vrais coûts de l'atelier (10 000 et 1 500 DH sont des hypothèses), et comment choisir le
   seuil sur un jeu de validation séparé pour que le coût annoncé ne soit pas optimiste.

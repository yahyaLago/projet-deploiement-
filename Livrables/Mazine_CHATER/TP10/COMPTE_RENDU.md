# Compte rendu — TP10 : mesurer, expliquer, livrer (MaintAI 1.0.0)

**Groupe :** Yahya BAID, Ahmed RAOUI, Wenn BOUKA, Mazine CHATER  ·  **Membres :** Mazine CHATER  ·  **Date :** 24/12/2026

> L'archive `Session12_TP10.zip` fournie pour la séance 12 est chiffrée (AES) et
> son dossier extrait `maintai-starter-tp10` est vide : le starter n'a pas pu
> être utilisé. Le TP10 a donc été reconstruit à partir du code du **TP9**
> (Mazine CHATER) et des consignes du **polycopié de la séance 12**
> (`S12_polycopie.pdf`), sans aucune autre source. Les prédictions ci-dessous
> ont été écrites avant de lancer les mesures, et n'ont pas été corrigées.

---

## 1. Mise en place (dans `Livrables/Mazine_CHATER/TP10`)

Le code du TP9 a été copié dans `TP10` (sans modèles, index, données, `.env` ni
caches), puis complété avec les modules du TP10. Comme le starter n'était pas
lisible, le compte initial « 27 failed, 106 passed » n'a pas pu être observé :
les tests du TP10 ont été écrits en même temps que les modules, à partir des
consignes du polycopié.

Commandes de mise en place :

```bash
pip install -e .
python -m maintai.dataset     # 5 000 relevés synthétiques, taux de panne 13,6 %
python -m maintai.train       # régression logistique standardisée
python -m pytest
```

Dernière ligne de `python -m pytest` après terminaison du TP :

```
133 passed, 4 warnings in 74.13s (0:01:14)
```

Le workflow de la racine du dépôt (`.github/workflows/ci.yml`) a un job `tp10`
dédié qui travaille dans `Livrables/Mazine_CHATER/TP10` : `ruff check`,
génération des données, entraînement, `python -m maintai.evaluation`,
`python -m maintai.explain` et `pytest`. Le dépôt du groupe n'a qu'un seul
`.github/workflows/ci.yml` à la racine ; le fichier local du TP10
(`TP10/.github/workflows/ci.yml`) est gardé à jour pour un dépôt séparé
(`TP/TP10`), et `tests/test_ci.py` vérifie que le job `tp10` existe bien à la
racine.

## 2. Sprint 1 : le seuil choisi par le coût

**Prédiction.** Le seuil le moins cher sera **plus bas que 0,3**, parce qu'une
panne ratée (faux négatif) coûte 10 000 DH contre 1 500 DH pour une fausse
alerte : il faut accepter beaucoup plus de fausses alertes pour ne pas rater
une panne. Si les probabilités sont justes, alerter vaut la peine dès que
`p × 10 000 > (1 − p) × 1 500`, soit `p > 1 500 / 11 500 = 0,130`. Le seuil le
moins cher devrait donc se situer autour de **0,13 à 0,20**, et le seuil du
meilleur F1 (qui traite les deux erreurs presque à égalité) sera plus haut,
**au-dessus de 0,3**.

**Mesure** (`python -m maintai.evaluation`, jeu de test : 1 000 relevés,
136 pannes) :

```
seuil  rappel  precision  f1     cout (DH)
0.05   0.971   0.366      0.531     383500
0.10   0.919   0.434      0.590     354500
0.15   0.875   0.500      0.636     348500
0.20   0.838   0.543      0.659     364000
0.25   0.794   0.581      0.671     397000
0.30   0.750   0.622      0.680     433000
0.35   0.721   0.649      0.683     459500
0.40   0.684   0.664      0.674     500500
0.45   0.640   0.702      0.669     545500
0.50   0.574   0.736      0.645     622000
0.55   0.529   0.766      0.626     673000
0.60   0.478   0.783      0.594     737000
0.65   0.456   0.805      0.582     762500
0.70   0.404   0.846      0.547     825000
0.75   0.360   0.907      0.516     877500
0.80   0.272   0.902      0.418     996000
0.85   0.243   0.943      0.386    1033000
0.90   0.162   0.957      0.277    1141500
0.95   0.096   1.000      0.174    1230000

Seuil theorique (cout)  : 0.130
Seuil le moins cher     : 0.15 (348500 DH)
Seuil du meilleur F1    : 0.35 (459500 DH)
Seuil 0,30 (ancien)     : 433000 DH
```

La prédiction est confirmée : le seuil le moins cher est **0,15**, bien plus
bas que 0,30, et proche du seuil théorique 0,130. Le détail des trois options
demandées par l'ADR 009 :

| Option | Rappel | Précision | F1 | FN | FP | Coût (DH) |
|---|---|---|---|---|---|---|
| Ancien seuil 0,30 | 0,750 | 0,622 | 0,680 | 34 | 62 | 433 000 |
| Meilleur F1 : 0,35 | 0,721 | 0,649 | 0,683 | 38 | 53 | 459 500 |
| **Le moins cher : 0,15** | **0,875** | **0,500** | **0,636** | **17** | **119** | **348 500** |

Le meilleur F1 (0,35) n'est pas le moins cher : le F1 compte une panne ratée
et une fausse alerte comme deux erreurs équivalentes, alors qu'une panne ratée
coûte 6,7 fois plus. À 0,15, on rate 17 pannes au lieu de 38 à 0,35 : les
21 pannes évitées économisent 210 000 DH, pour 66 fausses alertes en plus
(99 000 DH). Bilan : **111 000 DH d'économie** par rapport au meilleur F1 et
**84 500 DH** par rapport à l'ancien seuil 0,30. Le prix à payer est une
précision de 0,500 : une alerte sur deux est une fausse alerte, ce que
l'atelier doit accepter et savoir.

Fonctions de `maintai/evaluation.py` :

```python
def matrice_confusion(y_vrai, proba, seuil: float) -> dict[str, int]:
    """Compte les quatre cas : vrais positifs, faux positifs, faux negatifs, vrais negatifs."""
    vp = fp = fn = vn = 0
    for vrai, p in zip(y_vrai, proba, strict=True):
        alerte = p >= seuil
        if alerte and vrai:
            vp += 1
        elif alerte and not vrai:
            fp += 1
        elif not alerte and vrai:
            fn += 1
        else:
            vn += 1
    return {"vp": vp, "fp": fp, "fn": fn, "vn": vn}


def metriques(m: dict) -> dict[str, float]:
    """Rappel, precision et F1 a partir de la matrice ; 0.0 si division par 0."""
    vp, fp, fn = m["vp"], m["fp"], m["fn"]
    rappel = vp / (vp + fn) if (vp + fn) else 0.0
    precision = vp / (vp + fp) if (vp + fp) else 0.0
    f1 = 2 * precision * rappel / (precision + rappel) if (precision + rappel) else 0.0
    return {"rappel": round(rappel, 3), "precision": round(precision, 3), "f1": round(f1, 3)}


def cout(m: dict, cout_panne: float = COUT_PANNE,
         cout_alerte: float = COUT_ALERTE) -> float:
    """Cout total des erreurs : FN x cout panne + FP x cout fausse alerte."""
    return m["fn"] * cout_panne + m["fp"] * cout_alerte


def seuil_theorique(cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE) -> float:
    """p x cout_panne > (1 - p) x cout_alerte  =>  p > cout_alerte / (cout_alerte + cout_panne)."""
    return round(cout_alerte / (cout_alerte + cout_panne), 3)


def balayer(y_vrai, proba, cout_panne=COUT_PANNE, cout_alerte=COUT_ALERTE,
            seuils=SEUILS) -> list[dict]:
    """Une ligne par seuil : matrice, rappel, precision, F1 et cout total."""
    lignes = []
    for seuil in seuils:
        m = matrice_confusion(y_vrai, proba, seuil)
        met = metriques(m)
        lignes.append({"seuil": seuil, **m, **met,
                       "cout": cout(m, cout_panne, cout_alerte)})
    return lignes


def meilleur_seuil(lignes: list[dict]) -> dict:
    """Ligne du seuil le moins cher ; a cout egal, on garde le seuil le plus haut."""
    return min(lignes, key=lambda ligne: (ligne["cout"], -ligne["seuil"]))
```

`tests/test_evaluation.py` : **9 passed**. L'ADR 009
(`docs/adr/009-seuil-par-le-cout.md`) documente les coûts (10 000 DH / 1 500 DH),
les trois options, le choix de **0,15** et ce qu'il change pour l'atelier :
sur 1 000 cycles, 238 alertes (119 vraies pannes + 119 fausses alertes) et
17 pannes ratées au lieu de 34 à 0,30. Le seuil par défaut de
`maintai/config.py` est passé à `MAINTAI_THRESHOLD = "0.15"`, puis le modèle a
été réentraîné (`python -m maintai.train`) : `models/metrics.json` contient
`"threshold": 0.15`, rappel 0,875, précision 0,500. Après ce changement,
`python -m pytest` donnait 133 passed (seuls les tests de comportement et de
fiche dépendent du seuil).

## 3. Sprint 2 : expliquer une alerte

**Prédiction.** D'après la règle de `maintai/dataset.py`,
`risque = 0,08 × (température − 60) + 0,6 × (vibration − 3) + 0,03 × (charge − 60) + 0,00008 × (heures − 10 000)`.
En tenant compte de la dispersion de chaque variable (température : écart-type
10 → 0,8 ; vibration : environ 2,1 → 1,3 ; charge : 23 → 0,7 ; heures : 5 800
→ 0,46), l'ordre attendu après standardisation est :
**1. vibration, 2. température, 3. charge, 4. heures de fonctionnement**.

**Mesure** (`python -m maintai.explain`) :

```
Importance globale (coefficients standardises, |valeur| decroissante) :
  vibration_mm_s     +2.164
  temperature_c      +1.370
  load_pct           +1.248
  runtime_hours      +0.718

Explication du releve {'temperature_c': 72.5, 'vibration_mm_s': 6.1, 'load_pct': 85.0, 'runtime_hours': 15000} :
  base = -3.728
  vibration_mm_s     +3.125 (valeur 6.1)
  temperature_c      +1.733 (valeur 72.5)
  load_pct           +1.313 (valeur 85.0)
  runtime_hours      +0.619 (valeur 15000.0)
  logit = +3.062 -> probabilite = 0.9553
{"base": -3.728, "contributions": [{"feature": "vibration_mm_s", "valeur": 6.1, "standardisee": 1.444, "contribution": 3.125}, {"feature": "temperature_c", "valeur": 72.5, "standardisee": 1.265, "contribution": 1.733}, {"feature": "load_pct", "valeur": 85.0, "standardisee": 1.052, "contribution": 1.313}, {"feature": "runtime_hours", "valeur": 15000.0, "standardisee": 0.862, "contribution": 0.619}], "logit": 3.062, "failure_probability": 0.9553}
```

L'ordre prédit est exactement celui mesuré : vibration > température > charge >
heures de fonctionnement. L'exemple du polycopié redonne bien
`−3,728 + 3,125 + 1,733 + 1,313 + 0,619 = 3,062`, soit `0,9553` après
`1 / (1 + e^−3,062)`.

Fonctions de `maintai/explain.py` et route `POST /v1/explain` :

```python
def importance_globale(model) -> dict[str, float]:
    """Coefficient de chaque variable, dans l'ordre du contrat d'entree FEATURES."""
    coefficients = model.named_steps["clf"].coef_[0]
    return {feature: round(float(coef), 3)
            for feature, coef in zip(FEATURES, coefficients, strict=True)}


def contributions(model, releve: dict) -> dict:
    """Decomposition exacte du logit : base + somme des contributions = logit."""
    ligne = pd.DataFrame([releve])[FEATURES]
    standardisee = model.named_steps["scale"].transform(ligne)[0]
    coefficients = model.named_steps["clf"].coef_[0]
    base = float(model.named_steps["clf"].intercept_[0])
    detail = []
    for feature, coef, valeur_std in zip(FEATURES, coefficients, standardisee, strict=True):
        contribution = float(coef) * float(valeur_std)
        detail.append({
            "feature": feature,
            "valeur": round(float(releve[feature]), 3),
            "standardisee": round(float(valeur_std), 3),
            "contribution": round(contribution, 3),
        })
    detail.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    logit = base + sum(float(c) * float(v) for c, v in zip(coefficients, standardisee, strict=True))
    probabilite = 1.0 / (1.0 + math.exp(-logit))
    return {"base": round(base, 3), "contributions": detail,
            "logit": round(logit, 3), "failure_probability": round(probabilite, 4)}
```

```python
@router.post("/explain", response_model=ExplicationOut)
def explain(reading: SensorReading) -> ExplicationOut:
    """Explique une alerte : base + contributions = logit de la probabilite."""
    predictor = state.get("predictor")
    if predictor is None:                     # comme /predict : 503 sans modele
        raise HTTPException(
            status_code=503,
            detail="Modèle non chargé : lancez python -m maintai.train puis redémarrez l'API",
        )
    explication = contributions(predictor.model, reading.model_dump())
    prediction = predictor.predict(reading.model_dump())
    return ExplicationOut(
        **explication,
        threshold=prediction["threshold"],
        alert=prediction["alert"],
        model_version=prediction["model_version"],
    )
```

Appel réel de l'API (TestClient, clé de démonstration, sans Ollama) pour le
relevé 72,5 °C / 6,1 mm/s / 85 % / 15 000 h :

```
POST /v1/predict  200  {"failure_probability": 0.9553, "alert": true, "threshold": 0.15, "model_version": "2026-12-24T13:38:31Z"}
POST /v1/explain  200  {"base": -3.728, "contributions": [{"feature": "vibration_mm_s", "valeur": 6.1, "standardisee": 1.444, "contribution": 3.125}, {"feature": "temperature_c", "valeur": 72.5, "standardisee": 1.265, "contribution": 1.733}, {"feature": "load_pct", "valeur": 85.0, "standardisee": 1.052, "contribution": 1.313}, {"feature": "runtime_hours", "valeur": 15000.0, "standardisee": 0.862, "contribution": 0.619}], "logit": 3.062, "failure_probability": 0.9553, "threshold": 0.15, "alert": true, "model_version": "2026-12-24T13:38:31Z"}
POST /v1/explain  sans clé  401
```

La probabilité de `/v1/explain` (0,9553) est identique à celle de `/v1/predict` :
le relevé est remis dans l'ordre `FEATURES` puis standardisé par le `scale` du
modèle, et la base est bien l'intercept. `tests/test_explain.py` et
`tests/test_explain_api.py` vérifient cette cohérence, l'ordre des
contributions, l'invariance à l'ordre des champs, le 422 sur une valeur hors
bornes, le 401 sans clé et le 503 sans modèle.

**La phrase pour le chef d'équipe :** « Pour ce relevé (72,5 °C, 6,1 mm/s,
85 %, 15 000 h), la vibration est le premier facteur (+3,125 sur le logit),
devant la température (+1,733) et la charge (+1,313) ; la probabilité de panne
est de 0,9553, au-dessus du seuil de 0,15, donc la machine est signalée. Cela
décrit ce que le modèle a appris, pas une preuve physique de panne : une
vérification reste nécessaire. »

## 4. Sprint 3 : tester le comportement, documenter, livrer

`tests/test_comportement.py` : **7 tests**
- direction : pour chacune des 4 variables (`temperature_c`, `vibration_mm_s`,
  `load_pct`, `runtime_hours`), augmenter la variable augmente la probabilité
  (4 tests paramétrés) ;
- invariance : `dict(reversed(list(NORMAL.items())))` donne la même probabilité
  à `pytest.approx` près ;
- machine très usée (85 °C, 9 mm/s, 95 %, 19 000 h) : probabilité au-dessus de
  `get_settings().threshold` et `alert` vrai ;
- qualité minimale : au seuil choisi, le rappel sur le jeu de test reste
  supérieur ou égal à 0,85 (test fourni par le starter, qui ne passe qu'avec le
  seuil du sprint 1).

`docs/model_card.md` : chaque TODO est remplacé avec les chiffres du modèle
(seuil 0,15, version 1.0.0, coûts 10 000 / 1 500 DH, rappel 0,875, précision
0,500, 17 FN / 119 FP, coefficients, limites). `tests/test_model_card.py`
(**5 tests**) vérifie que la fiche cite « Seuil utilisé : 0,15 » (le seuil de
`config.py`), la version du code, les coûts et les limites, sans « TODO ».

Version et livraison : `__version__ = "1.0.0"` dans `maintai/__init__.py`, la
même version dans `pyproject.toml` et dans la fiche, puis `pip install -e .` à
nouveau. Tag `v1.0.0` poussé : la CI construit l'image et tente de publier
`ghcr.io/<compte>/maintai:v1.0.0`. Résultat observé sur le run du tag
`v1.0.0` : tous les jobs de tests et de build sont **verts** (dont `tp10`,
`test`, `tp8`, `tp9`, `tp9-yahya`, `tp9-wenn`), seul le job `image` échoue à
l'étape de publication avec `permission_denied: write_package`. Le package
`ghcr.io/yahyaLago/maintai` existe déjà avec les tags `v0.5.0` et `v0.5.1`
(poussés depuis un autre dépôt) : le `GITHUB_TOKEN` de ce dépôt-ci n'a pas le
droit d'y écrire. L'image est donc construite et testée par la CI, mais pas
publiée en `v1.0.0` tant que le package `maintai` n'est pas rattaché à ce
dépôt (ou qu'un jeton avec `write:packages` n'est pas utilisé dans le
workflow).

### Classement des fichiers de `tests/` par niveau

| Niveau | Fichiers | Tests |
|---|---|---|
| Données | `test_data.py` | 3 |
| Modèle | `test_train.py` (3), `test_evaluation.py` (9), `test_explain.py` (5), `test_comportement.py` (7) | 24 |
| API | `test_api.py` (7), `test_security.py` (5), `test_monitoring.py` (6), `test_explain_api.py` (5), `test_assistant_api.py` (10) | 33 |
| Client et interface | `test_client.py` (3), `test_cli.py` (2), `test_ui.py` (3) | 8 |
| RAG et LLM | `test_rag.py` (13), `test_llm.py` (10), `test_answer.py` (8), `test_securite_rag.py` (10) | 41 |
| Livraison | `test_ci.py` (6), `test_docker.py` (6), `test_package.py` (2), `test_tracking.py` (5), `test_model_card.py` (5) | 24 |
| **Total** | 22 fichiers | **133** |

## 5. Git, CI et vérifications finales

- Code TP10 : `maintai/evaluation.py`, `maintai/explain.py`, `maintai/config.py`
  (seuil 0,15), `maintai/__init__.py` (1.0.0), `maintai/api/main.py` et
  `schemas.py` (`POST /v1/explain`).
- Documentation : `COMPTE_RENDU.md`, `docs/adr/009-seuil-par-le-cout.md`,
  `docs/model_card.md`, section TP10 du `README.md`.
- Tests ajoutés : `test_evaluation.py`, `test_explain.py`,
  `test_explain_api.py`, `test_comportement.py`, `test_model_card.py`.
- Vérifications locales : `ruff check maintai tests ui` OK ; `python -m
  maintai.evaluation` et `python -m maintai.explain` OK ; `python -m pytest`
  → **133 passed**.
- CI : job `tp10` dans `.github/workflows/ci.yml` (racine), qui rejoue les
  mêmes étapes sur `Livrables/Mazine_CHATER/TP10` ; le workflow local TP10
  reste valable pour le dépôt `TP/TP10` du starter.
- Runs GitHub Actions du 24/12/2026 : branche `main` (commit `64db4de`) →
  runs `51601338571` (`ci`) et `51601338663` (`Projet - CI`) **verts** ; tag
  `v1.0.0` → run `51601953086`, puis `51603085136` après relance du tag :
  job `tp10` **vert** aux deux runs, seul le job `image` (publication ghcr)
  échoue en `permission_denied: write_package` (package `maintai` déjà créé
  par un autre dépôt). Côté projet, le tag `v1.0` publie `predimaint` et
  `predimaint-ui` ; le run `Projet - CI` du tag `v1.0.0` est également vert
  après relance (`51603085054`).

### Ticket de sortie (séance 12)

1. **Pourquoi l'exactitude de MaintAI (0,864) ne prouve-t-elle rien ?** Parce
   qu'une machine qui ne signale jamais de panne obtient la même exactitude
   (0,864) : les pannes sont rares (13,6 %), donc les vrais négatifs dominent.
   Seuls le rappel (0,875) et le F1 montrent ce que le modèle apporte.
2. **Pourquoi le seuil du meilleur F1 n'est-il pas le moins cher ?** Le F1
   compte les deux erreurs presque à égalité ; ici une panne ratée coûte
   10 000 DH contre 1 500 DH pour une fausse alerte. Le seuil 0,35 (meilleur
   F1) rate 38 pannes et coûte 459 500 DH, contre 348 500 DH à 0,15 (17 pannes
   ratées).
3. **Base + contributions = logit : que vérifie ce calcul, et que ne dit-il
   pas sur la machine ?** Il vérifie que la décomposition locale est exacte et
   cohérente avec la probabilité de `/v1/predict`. Il décrit le modèle
   (variables qui poussent le score), pas la cause physique d'une panne ni son
   mode.
4. **Ce qui reste flou avant la soutenance :** le choix des coûts réels de
   l'atelier (10 000 / 1 500 DH sont des hypothèses), la précision de 0,500 au
   seuil 0,15 (une alerte sur deux est fausse), et la publication ghcr selon
   les droits du compte GitHub.

# Compte rendu · TP10 : MaintAI 1.0, mesuré, expliqué, documenté

**Groupe :** Yahya BAID, Ahmed RAOUI, Wenn BOUKA, Mazine CHATER  ·  **Membres :** Yahya BAID  ·  **Date :** 24/12/2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP10.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `Livrables/Yahya_BAID/TP10`)

Dernière ligne de `python -m pytest` avant d'écrire le moindre code :

```
27 failed, 106 passed, 4 warnings in 16.77s
```

> Le dépôt du groupe a un seul `ci.yml`, avec un job par TP et par étudiant. J'ai donc ajouté le job `tp10-yahya` au lieu
> de remplacer le fichier, et `test_ci.py` accepte ce job dédié, comme au TP9. Avec le `test_ci.py` d'origine : 28 failed.

## 2. Sprint 1 : mesurer, puis choisir le seuil par le coût

**Prédiction.** Avec une panne ratée à 10 000 DH et une fausse alerte à 1 500 DH, le seuil le moins cher sera-t-il plus haut ou plus bas que 0,3 ? Pourquoi ?

_À compléter par Yahya._

Vos fonctions `matrice_confusion`, `metriques`, `cout`, `meilleur_seuil` et `seuil_theorique` :

```python
def matrice_confusion(y_vrai, proba, seuil: float) -> dict:
    """Les quatre cases : vrais positifs, faux positifs, faux négatifs, vrais négatifs."""
    m = {"vp": 0, "fp": 0, "fn": 0, "vn": 0}
    for y, p in zip(y_vrai, proba):
        alerte = p >= seuil
        if alerte and y == 1:
            m["vp"] += 1
        elif alerte:
            m["fp"] += 1
        elif y == 1:
            m["fn"] += 1
        else:
            m["vn"] += 1
    return m


def metriques(m: dict) -> dict:
    """Rappel, précision et F1 à partir de la matrice ; 0 quand la division est impossible."""
    vp, fp, fn = m["vp"], m["fp"], m["fn"]
    rappel = vp / (vp + fn) if vp + fn else 0.0
    precision = vp / (vp + fp) if vp + fp else 0.0
    f1 = 2 * rappel * precision / (rappel + precision) if rappel + precision else 0.0
    return {"rappel": round(rappel, 3), "precision": round(precision, 3), "f1": round(f1, 3)}


def cout(m: dict, cout_panne: float, cout_alerte: float) -> float:
    """Une panne ratée coûte cout_panne ; une fausse alerte coûte cout_alerte."""
    return m["fn"] * cout_panne + m["fp"] * cout_alerte


def meilleur_seuil(lignes: list[dict]) -> dict:
    """Le seuil de plus faible coût ; à coût égal, le plus haut (moins d'alertes)."""
    return min(lignes, key=lambda ligne: (ligne["cout"], -ligne["seuil"]))


def seuil_theorique(cout_panne: float, cout_alerte: float) -> float:
    """Le seuil qui minimise le coût si les probabilités du modèle sont justes (bien calibrées)."""
    # Alerter vaut la peine quand p × cout_panne > (1 - p) × cout_alerte
    return cout_alerte / (cout_alerte + cout_panne)
```

Sortie de `python -m maintai.evaluation` :

```
 seuil   VP   FP   FN   VN  rappel précision     F1   coût (DH)
  0.05  132  229    4  635   0.971     0.366  0.531     383,500
  0.10  125  163   11  701   0.919     0.434  0.590     354,500
  0.15  119  119   17  745   0.875     0.500  0.636     348,500  <- le moins cher
  0.20  114   96   22  768   0.838     0.543  0.659     364,000
  0.25  108   78   28  786   0.794     0.581  0.671     397,000
  0.30  102   62   34  802   0.750     0.622  0.680     433,000
  0.35   98   53   38  811   0.721     0.649  0.683     459,500
  0.40   93   47   43  817   0.684     0.664  0.674     500,500
  0.45   87   37   49  827   0.640     0.702  0.669     545,500
  0.50   78   28   58  836   0.574     0.736  0.645     622,000
  0.55   72   22   64  842   0.529     0.766  0.626     673,000
  0.60   65   18   71  846   0.478     0.783  0.594     737,000
  0.65   62   15   74  849   0.456     0.805  0.582     762,500
  0.70   55   10   81  854   0.404     0.846  0.547     825,000
  0.75   49    5   87  859   0.360     0.907  0.516     877,500
  0.80   37    4   99  860   0.272     0.902  0.418     996,000
  0.85   33    2  103  862   0.243     0.943  0.386   1,033,000
  0.90   22    1  114  863   0.162     0.957  0.277   1,141,500
  0.95   13    0  123  864   0.096     1.000  0.174   1,230,000
Seuil théorique : 0.130 ; seuil mesuré le moins cher : 0.15
Pour l'adopter : python -m maintai.train --threshold 0.15
```

| | Seuil 0,3 (avant) | Meilleur F1 | Le moins cher |
|---|---|---|---|
| seuil | 0,30 | 0,35 | **0,15** |
| rappel / précision | 0,750 / 0,622 | 0,721 / 0,649 | 0,875 / 0,500 |
| coût pour 1 000 relevés (DH) | 433 000 | 459 500 | **348 500** |

Pourquoi le seuil du meilleur F1 n'est-il pas le moins cher ?

Le F1 compte les deux erreurs comme si elles coûtaient pareil, alors qu'une panne ratée coûte 6,7 fois plus cher qu'une
fausse alerte. En passant de 0,15 à 0,35, on évite 66 fausses alertes (99 000 DH), mais on rate 21 pannes de plus
(210 000 DH) : 111 000 DH de perdu.

Après le sprint 1 : `17 failed, 116 passed, 4 warnings in 17.22s`.

## 3. Sprint 2 : expliquer le modèle

Sortie de `python -m maintai.explain` :

```
Coefficients (effet d'un écart-type sur le logit) : {'temperature_c': 1.37, 'vibration_mm_s': 2.164, 'load_pct': 1.248, 'runtime_hours': 0.718}
Importance par permutation (baisse de l'average precision) : {'temperature_c': 0.171, 'vibration_mm_s': 0.519, 'load_pct': 0.162, 'runtime_hours': 0.055}
Relevé : {'temperature_c': 72.5, 'vibration_mm_s': 6.1, 'load_pct': 85.0, 'runtime_hours': 15000}
  base (relevé moyen) : -3.728
  vibration_mm_s   +3.125
  temperature_c    +1.733
  load_pct         +1.313
  runtime_hours    +0.619
  logit = +3.062  ->  probabilité 0.9553
  le modèle donne : 0.9553
```

L'ordre des variables (coefficients, puis permutation) est-il le même ? Est-il celui que vous attendiez en lisant `maintai/dataset.py` ?

Oui, le même ordre dans les deux cas : vibration, température, charge, heures. La charge et la température sont proches
(0,162 et 0,171 par permutation).

C'est aussi l'ordre de la règle de `dataset.py`, à condition de multiplier chaque coefficient par l'écart-type de sa
variable : vibration 0,6 × 2,1 ≈ 1,27 ; température 0,08 × 10 = 0,80 ; charge 0,03 × 23 ≈ 0,69 ; heures
0,00008 × 5 774 ≈ 0,46. Les coefficients bruts seuls ne se comparent pas, car les unités sont différentes.

Ce que j'attendais avant de lancer : _à compléter par Yahya._

Vos fonctions `importance_globale`, `contributions` et la route `/v1/explain` :

```python
def importance_globale(model) -> dict:
    """Le coefficient de chaque variable standardisée : l'effet d'un écart-type sur le logit."""
    coefs = model.named_steps["clf"].coef_[0]
    return {f: round(float(c), 3) for f, c in zip(FEATURES, coefs)}


def contributions(model, releve: dict) -> dict:
    """Valeurs SHAP exactes d'un relevé, sur l'échelle du logit."""
    clf = model.named_steps["clf"]
    z = model.named_steps["scale"].transform(pd.DataFrame([releve])[FEATURES])[0]
    parts = {f: float(c * v) for f, c, v in zip(FEATURES, clf.coef_[0], z)}
    base = float(clf.intercept_[0])
    logit = base + sum(parts.values())          # on additionne avant d'arrondir
    triees = sorted(parts.items(), key=lambda fv: abs(fv[1]), reverse=True)
    return {
        "base": round(base, 3),
        "contributions": {f: round(v, 3) for f, v in triees},
        "logit": round(logit, 3),
        "probabilite": round(1 / (1 + math.exp(-logit)), 4),
    }


@router.post("/explain", response_model=ExplicationOut)
def explain(reading: SensorReading) -> ExplicationOut:
    """TP10 : la probabilité, et ce que chaque variable y a contribué."""
    predictor = state.get("predictor")
    if predictor is None:
        raise HTTPException(
            status_code=503,
            detail="Modèle non chargé : lancez python -m maintai.train puis redémarrez l'API",
        )
    return ExplicationOut(**contributions(predictor.model, reading.model_dump()))
```

Un relevé de votre choix envoyé à `/v1/explain` (dans `/docs`), et ce que vous diriez au chef d'équipe en une phrase :

```
POST /v1/explain
{"temperature_c": 62, "vibration_mm_s": 7.5, "load_pct": 45, "runtime_hours": 9000}

200
{"probabilite":0.5405,"base":-3.728,"contributions":{"vibration_mm_s":4.542,"load_pct":-0.819,"temperature_c":0.293,"runtime_hours":-0.126}}

POST /v1/predict, même relevé : failure_probability 0.5405, alert true, threshold 0.15
```

« Cette machine a 54 % de risque de panne selon le modèle, presque uniquement à cause de sa vibration (7,5 mm/s) ; sa charge
est faible et sa température normale, donc commencez par contrôler la vibration. »

Après le sprint 2 : `10 failed, 123 passed, 4 warnings in 16.49s`.

## 4. Sprint 3 : tester le comportement, documenter, livrer

Vos tests de `tests/test_comportement.py` :

```python
@pytest.mark.parametrize("variable", FEATURES)
def test_plus_d_usure_ne_fait_jamais_baisser_le_risque(model, variable):
    # Partir de NORMAL, augmenter seulement `variable` de HAUSSES[variable] : la probabilité doit monter.
    plus_use = {**NORMAL, variable: NORMAL[variable] + HAUSSES[variable]}
    assert proba(model, plus_use) > proba(model, NORMAL)


def test_l_ordre_des_champs_ne_change_rien(model):
    # Le même relevé, avec ses champs dans l'ordre inverse : la même probabilité (pytest.approx).
    inverse = dict(reversed(list(NORMAL.items())))
    assert list(inverse) != list(NORMAL)
    assert proba(model, inverse) == pytest.approx(proba(model, NORMAL))


def test_une_machine_tres_usee_declenche_une_alerte(model):
    # 85 °C, 9 mm/s, 95 % de charge, 19 000 h : la probabilité doit atteindre le seuil de get_settings().
    usee = {"temperature_c": 85.0, "vibration_mm_s": 9.0, "load_pct": 95.0, "runtime_hours": 19000}
    assert proba(model, usee) >= get_settings().threshold
```

Classez les fichiers de `tests/` par niveau (un fichier peut apparaître deux fois) :

| Niveau | Fichiers |
|---|---|
| données (colonnes attendues, fichier refusé, découpage stratifié) | `test_data`, `test_monitoring` |
| modèle (meilleur que la baseline, qualité minimale, direction, invariance, explications) | `test_train`, `test_tracking`, `test_evaluation`, `test_explain`, `test_comportement` |
| API (une requête HTTP, son code et sa réponse : 200, 401, 403, 422, 503) | `test_api`, `test_security`, `test_assistant_api`, `test_explain_api` |
| client et interface (le client Python, l'application Streamlit) | `test_client`, `test_ui`, `test_cli` |
| RAG et LLM (recherche, réponses citées, injections, avec un faux LLM) | `test_rag`, `test_answer`, `test_llm`, `test_securite_rag` |
| livraison (paquet, Docker, CI, fiche du modèle) | `test_package`, `test_docker`, `test_ci`, `test_model_card` |

La fiche `docs/model_card.md` est remplie (`tests/test_model_card.py` passe) : **oui**.

Dernière ligne de `python -m pytest` : `133 passed, 4 warnings in 15.27s`.

Le tag `v1.0.0` et l'image publiée sur `ghcr.io` (lien) :

_À compléter après la fusion._

## 5. Décision : l'ADR 009 « le seuil par le coût »

Copiez `docs/adr/000-modele.md` en `docs/adr/009-seuil-par-le-cout.md`. Les coûts retenus, le seuil choisi, ce qu'il coûte et ce qu'il change pour l'atelier (nombre d'alertes, pannes encore ratées).

Rédigé dans `docs/adr/009-seuil-par-le-cout.md`. Seuil **0,15**, 348 500 DH pour 1 000 relevés, soit 84 500 DH de moins qu'à
0,30. L'atelier reçoit 238 alertes au lieu de 164, dont la moitié sont fausses, et 17 pannes sur 136 passent encore (34 avant).

## 6. Questions de compréhension

1. Le modèle a une exactitude de 0,864, exactement comme la méthode qui ne prédit jamais de panne. Est-il inutile ?

   Non. L'exactitude est la même, mais pas les erreurs. « Jamais de panne » rate les 136 pannes (1 360 000 DH) ; MaintAI au
   seuil 0,15 en voit 119 et coûte 348 500 DH. Comme 86,4 % des relevés sont sains, l'exactitude récompense surtout le fait de
   ne rien signaler.

2. Un collègue propose le seuil 0,5 « parce que c'est le milieu ». Que lui répondez-vous, chiffres à l'appui ?

   0,5 n'est le bon seuil que si les deux erreurs coûtent pareil. Ici il rate 58 pannes sur 136 et coûte 622 000 DH, contre 17
   pannes ratées et 348 500 DH à 0,15. Le seuil théorique est 1 500 / (1 500 + 10 000) = 0,13.

3. Pour ce modèle, base + contributions = logit. Pourquoi ce calcul exact ne marcherait-il pas tel quel pour une forêt aléatoire ?

   Une forêt n'a ni coefficients ni intercept : elle fait la moyenne de nombreux arbres, et l'effet d'une variable dépend de la
   valeur des autres. « Coefficient × valeur standardisée » n'existe donc pas. Il faut un autre calcul des valeurs SHAP, comme
   TreeSHAP, qui tient compte de ces interactions.

4. Un test de comportement échoue après un nouvel entraînement, alors que tous les tests unitaires passent. Que s'est-il probablement passé ?

   Le code est correct, mais le modèle a appris autre chose, le plus souvent parce que les données ont changé : étiquettes
   inversées, unité ou colonne modifiée, trop peu de pannes, relevés non représentatifs. On compare les données au jeu
   précédent (version DVC, dérive) et on ne livre pas ce modèle.


## 7. Le rendu Git

Branche, commits, lien de la pull request, état de la CI (verte ?), tag :

Branche `tp10-yahya`. Commits, pull request, CI et tag : _à compléter après le push._

## 8. Ce qui reste flou

_À compléter par Yahya._

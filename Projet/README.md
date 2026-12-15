# PrediMaint — prédiction de panne de machines

Projet du module *Développement et déploiement d'applications intelligentes*
(S2). Sujet n° 1 : à partir des relevés de capteurs d'une machine (températures,
vitesse, couple, usure d'outil), estimer la **probabilité de panne** du cycle
courant et aider le responsable de maintenance à décider d'un arrêt préventif.

Le système est une **aide à la décision** : il produit un score et un niveau
d'alerte, il ne déclenche aucun arrêt automatique. Un **assistant documentaire**
retrouve en plus la procédure adaptée dans cinq fiches de maintenance et cite
sa source (recherche TF-IDF locale, sans appel externe).

- Étude de conception : [`docs/etude-de-conception.md`](docs/etude-de-conception.md)
- Jeu de données : AI4I 2020 (UCI, CC BY 4.0), 10 000 cycles, ~3,4 % de pannes
- Cible : `Machine failure` (0/1), métrique principale **F2** + **rappel**
- Groupe : Mazine CHATER, Yahya BAID, Wenn BOUKA, Ahmed RAOUI

## Ce qui est en place

| Brique | État |
|---|---|
| Étude de conception (sections 0 à 11) | faite |
| Chargement des données + générateur synthétique | fait |
| Pipeline DVC `download` → `train` (`dvc repro`, `dvc.lock`, `params.yaml`) | fait |
| Entraînement Random Forest, baselines, seuil par validation croisée | fait |
| Métriques (F2, rappel, précision, PR-AUC, Brier, fausses alertes) et MLflow | fait |
| API FastAPI `/predict` + `/health` + `/model` + `/assistant`, clé `X-API-Key` | faite |
| Validation Pydantic des plages physiques | faite |
| Assistant documentaire sourcé (5 fiches, TF-IDF extractif, sans LLM) | fait |
| Interface Streamlit (score, facteurs, assistant maintenance) | faite |
| Tests pytest (47 tests) | faits |
| Test de charge (`scripts/load_test.py`, p95 < 150 ms) | fait et vert |
| Dockerfile + `docker-compose.yml` (API + UI) | faits |
| CI GitHub Actions (ruff + pytest + build Docker + test de charge) | faite |

**Résultat mesuré** (AI4I, 8 000 cycles d'entraînement / 2 000 de test,
seuil 0,31) : rappel **0,853**, F2 **0,858**, précision **0,879**, fausses
alertes **0,41 %**, gain de F2 sur la baseline logistique **+0,359**. Les trois
critères qualité du cahier des charges sont atteints. Le test de charge sur
l'API locale donne **100 % de HTTP 200** et un **p95 de 66,8 ms** pour 100
requêtes séquentielles (critère : 150 ms). Le détail, la raison pour laquelle
le rappel plafonne vers 0,85 et le diagnostic de calibration sont dans
l'[étude de conception](docs/etude-de-conception.md) (section 5.4).

## Structure

```text
Projet/
├── docs/
│   ├── etude-de-conception.md    # le livrable demandé
│   └── fiches/                   # 5 fiches de maintenance (corpus de l'assistant)
├── src/predimaint/
│   ├── config.py                 # environnement, chemins, version
│   ├── schemas.py                # contrat Pydantic (entrée/sortie)
│   ├── features.py               # variables dérivées, ordre figé
│   ├── data.py                   # AI4I + générateur synthétique
│   ├── train.py                  # entraînement, baselines, MLflow
│   ├── explain.py                # facteurs contributifs (heuristique)
│   ├── predict.py                # chargement du bundle, prédiction, mode probable
│   ├── rag.py                    # assistant documentaire TF-IDF + citations
│   ├── security.py               # vérification de la clé API
│   └── api.py                    # FastAPI
├── ui/app.py                     # Streamlit
├── scripts/
│   ├── download_data.py          # téléchargement UCI + SHA-256
│   ├── train.py                  # lance l'entraînement sans PYTHONPATH
│   └── load_test.py              # 100 requêtes séquentielles, p95 < 150 ms
├── reports/metrics.json          # métriques du dernier entraînement (suivi DVC)
├── dvc.yaml, dvc.lock            # pipeline DVC
├── params.yaml                   # paramètres d'entraînement (DVC)
├── tests/                        # pytest
├── Dockerfile                    # image de l'API (fiches incluses)
├── Dockerfile.ui                 # image de l'interface (Streamlit)
├── docker-compose.yml
└── requirements*.txt
```

## Démarrage rapide

```bash
cd Projet
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # Linux/macOS
pip install -r requirements-dev.txt
pip install -e .                   # rend `predimaint` importable partout

# 1. la configuration
copy .env.example .env            # puis changez PREDIMAINT_API_KEY

# 2a. la chaîne complète avec DVC (téléchargement vérifié + entraînement)
dvc repro
dvc metrics show

# 2b. ou à la main, étape par étape
python scripts/download_data.py
python scripts/train.py            # écrit models/model.joblib, journalise dans MLflow
# sans réseau : python scripts/train.py --synthetic

# 3. l'API
set PREDIMAINT_API_KEY=changez-moi # PowerShell : $env:PREDIMAINT_API_KEY="changez-moi"
uvicorn predimaint.api:app --port 8000

# 4. l'interface, dans un autre terminal
streamlit run ui/app.py
```

API : <http://localhost:8000/docs> — interface : <http://localhost:8501>

## Utiliser l'API

```bash
curl -X POST http://localhost:8000/predict ^
  -H "Content-Type: application/json" ^
  -H "X-API-Key: changez-moi" ^
  -d "{\"product_type\":\"M\",\"air_temperature_k\":298.1,\"process_temperature_k\":308.6,\"rotational_speed_rpm\":1551,\"torque_nm\":42.8,\"tool_wear_min\":0}"
```

Réponse (modèle réel, seuil 0,31) :

```json
{
  "prediction": 0,
  "failure_probability": 0.0,
  "threshold": 0.31,
  "alert_level": "low",
  "likely_mode": null,
  "top_factors": [
    {"feature": "tool_wear_min", "value": 0.0, "contribution": 0.318},
    {"feature": "wear_torque", "value": 0.0, "contribution": 0.258},
    {"feature": "power_w", "value": 6951.591, "contribution": 0.161}
  ],
  "model_version": "0.1.0"
}
```

`likely_mode` est une piste de diagnostic déduite des seuils constructeur
(TWF, HDF, PWF, OSF ou `null`), pas une sortie du modèle : elle sert à
orienter l'assistant documentaire.

```bash
curl -X POST http://localhost:8000/assistant \
  -H "Content-Type: application/json" \
  -H "X-API-Key: changez-moi" \
  -d "{\"question\":\"usure de l'outil, faut-il changer la plaquette ?\"}"
```

La réponse contient un extrait de fiche et ses sources (`document`, `section`,
`mode`, `extrait`, `score`). Le champ facultatif `failure_mode` restreint la
recherche à une fiche (TWF, HDF, PWF, OSF, RNF).

Codes d'erreur : **401** clé absente ou fausse, **422** valeur manquante ou
hors bornes, **503** modèle non chargé (ou fiches introuvables pour
`/assistant`).

## Tests, qualité et charge

```bash
pytest -q
ruff check src ui tests scripts

# API démarrée, modèle chargé :
python scripts/load_test.py --url http://localhost:8000 --api-key changez-moi
```

Les tests n'ont besoin ni de réseau ni du vrai jeu de données : ils entraînent
une petite forêt sur le jeu synthétique (fixture de session). Le test de
charge envoie 100 requêtes séquentielles (plus 5 d'échauffement), vérifie
100 % de HTTP 200 et un p95 sous 150 ms ; il échoue sinon. La CI
(`.github/workflows/projet-ci.yml`) enchaîne ruff, pytest, la construction de
l'image Docker avec un contrôle `/health`, puis ce test de charge sur un petit
modèle synthétique.

## DVC

```bash
dvc repro          # rejoue download et/ou train si code, données ou params ont changé
dvc metrics show   # relit reports/metrics.json (seuil, F2, rappel, Brier, ...)
dvc dag            # graphe download -> train
```

`dvc.lock` et `reports/metrics.json` sont suivis dans Git ; `data/raw/` et
`models/` restent hors Git. Aucun stockage distant n'est configuré : le cache
DVC est local, et `dvc repro` reconstruit tout depuis l'URL UCI vérifiée par
SHA-256.

## Docker

```bash
# le modèle doit exister avant le démarrage : models/model.joblib
docker compose up --build
```

- API : <http://localhost:8000/docs>
- UI : <http://localhost:8501>

L'API et l'interface ont chacune leur image : l'API n'embarque ni Streamlit,
ni MLflow, ni les tests, mais elle embarque les fiches `docs/fiches/` pour
l'assistant ; l'interface n'embarque pas scikit-learn.

## Choix assumés

- **Seuil appris par validation croisée**, jamais sur le jeu de test : un seuil
  choisi sur le test serait une fuite déguisée.
- **Probabilités non calibrées, et c'est dit** : diagnostic mesuré à chaque
  entraînement (score de Brier 0,0088 ; la zone 0,05–0,31 surestime le risque).
  Le seuil 0,31 est un point de fonctionnement orienté rappel ; une
  calibration Platt/isotone est la prochaine étape si l'on veut afficher un
  vrai pourcentage de risque.
- **Un seul artefact** `models/model.joblib` : modèle, seuil, variables,
  métriques et statistiques de référence dans le même fichier.
- **Facteurs contributifs heuristiques** : importance globale × écart
  standardisé, pas SHAP. C'est documenté comme une approximation.
- **`n_jobs=1` au service** : la forêt est entraînée en parallèle, mais le
  scoring d'une ligne est plus rapide sans pool de threads (latence divisée
  environ par deux).
- **Assistant extractif, pas génératif** : recherche TF-IDF et citation de
  l'extrait retrouvé, sans LLM ni appel réseau ; aucune hallucination possible,
  mais pas de reformulation non plus. Les fiches sont des documents
  pédagogiques fictifs.
- **L'API démarre sans modèle** : `/health` reste observable, `/predict`
  répond 503 avec la commande à lancer.
- **Données hors Git, chaîne versionnée par DVC** : `dvc repro` rejoue
  téléchargement vérifié puis entraînement.

## Suite

- [x] Mesurer sur le vrai AI4I et comparer aux critères d'acceptation
- [x] API, interface et `docker compose` validés en local
- [x] Versionner les données avec DVC
- [x] CI : exécuter aussi le test de charge p95 < 150 ms
- [x] Assistant RAG (bonus) sur les fiches de maintenance
- [ ] Calibrer les probabilités (Platt / isotone) pour afficher un vrai risque
- [ ] Configurer un stockage DVC distant et rejouer `dvc repro` en CI
- [ ] Brancher éventuellement un générateur de texte sur `Assistant.search()`

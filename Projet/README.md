# PrediMaint — prédiction de panne de machines

Projet du module *Développement et déploiement d'applications intelligentes*
(S2). Sujet n° 1 : à partir des relevés de capteurs d'une machine (températures,
vitesse, couple, usure d'outil), estimer la **probabilité de panne** du cycle
courant et aider le responsable de maintenance à décider d'un arrêt préventif.

Le système est une **aide à la décision** : il produit un score et un niveau
d'alerte, il ne déclenche aucun arrêt automatique.

- Étude de conception : [`docs/etude-de-conception.md`](docs/etude-de-conception.md)
- Jeu de données : AI4I 2020 (UCI, CC BY 4.0), 10 000 cycles, ~3,4 % de pannes
- Cible : `Machine failure` (0/1), métrique principale **F2** + **rappel**

## Ce qui est en place

| Brique | État |
|---|---|
| Étude de conception (sections 1 à 9) | faite |
| Chargement des données + générateur synthétique | fait |
| Entraînement Random Forest, baselines, seuil par validation croisée | fait |
| Métriques (F2, rappel, précision, PR-AUC, fausses alertes) et MLflow | fait |
| API FastAPI `/predict` + `/health` + `/model`, clé `X-API-Key` | faite |
| Validation Pydantic des plages physiques | faite |
| Interface Streamlit | faite |
| Tests pytest | faits |
| Dockerfile + `docker-compose.yml` (API + UI) | faits |
| CI GitHub Actions (ruff + pytest + build) | faite |

**Premier résultat** (AI4I, 8 000 cycles d'entraînement / 2 000 de test,
seuil 0,31) : rappel **0,853**, F2 **0,858**, précision **0,879**, fausses
alertes **0,4 %**. Les trois critères du cahier des charges sont atteints.
Le détail, et la raison pour laquelle le rappel plafonne vers 0,85, sont dans
l'[étude de conception](docs/etude-de-conception.md) (section 5.4).

## Structure

```text
Projet/
├── docs/etude-de-conception.md   # le livrable demandé
├── src/predimaint/
│   ├── config.py                 # environnement, chemins, version
│   ├── schemas.py                # contrat Pydantic (entrée/sortie)
│   ├── features.py               # variables dérivées, ordre figé
│   ├── data.py                   # AI4I + générateur synthétique
│   ├── train.py                  # entraînement, baselines, MLflow
│   ├── explain.py                # facteurs contributifs (heuristique)
│   ├── predict.py                # chargement du bundle, prédiction
│   ├── security.py               # vérification de la clé API
│   └── api.py                    # FastAPI
├── ui/app.py                     # Streamlit
├── scripts/download_data.py      # téléchargement UCI + SHA-256
├── tests/                        # pytest
├── Dockerfile                    # image de l'API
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

# 1. les données (ou --synthetic si pas de réseau)
python scripts/download_data.py

# 2. le modèle (écrit models/model.joblib et journalise dans mlruns/)
python -m predimaint.train

# 3. la configuration
copy .env.example .env            # puis changez PREDIMAINT_API_KEY

# 4. l'API
set PREDIMAINT_API_KEY=changez-moi
uvicorn predimaint.api:app --port 8000

# 5. l'interface, dans un autre terminal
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

Réponse :

```json
{
  "prediction": 0,
  "failure_probability": 0.07,
  "threshold": 0.42,
  "alert_level": "low",
  "top_factors": [
    {"feature": "tool_wear_min", "value": 0.0, "contribution": 0.11}
  ],
  "model_version": "0.1.0"
}
```

Codes d'erreur : **401** clé absente ou fausse, **422** valeur manquante ou
hors bornes, **503** modèle non chargé.

## Tests et qualité

```bash
pytest -q
ruff check src ui tests scripts
```

Les tests n'ont besoin ni de réseau ni du vrai jeu de données : ils entraînent
une petite forêt sur le jeu synthétique (fixture de session).

## Docker

```bash
# le modèle doit exister avant le démarrage : models/model.joblib
docker compose up --build
```

- API : <http://localhost:8000/docs>
- UI : <http://localhost:8501>

L'API et l'interface ont chacune leur image : l'API n'embarque ni Streamlit,
ni MLflow, ni les tests ; l'interface n'embarque pas scikit-learn.

## Choix assumés

- **Seuil appris par validation croisée**, jamais sur le jeu de test : un seuil
  choisi sur le test serait une fuite déguisée.
- **Un seul artefact** `models/model.joblib` : modèle, seuil, variables,
  métriques et statistiques de référence dans le même fichier.
- **Facteurs contributifs heuristiques** : importance globale × écart
  standardisé, pas SHAP. C'est documenté comme une approximation.
- **L'API démarre sans modèle** : `/health` reste observable, `/predict`
  répond 503 avec la commande à lancer.
- **Données hors Git** : script de téléchargement vérifié par SHA-256, DVC
  prévu pour la suite.

## Suite

- [x] Mesurer sur le vrai AI4I et comparer aux critères d'acceptation
- [x] API, interface et `docker compose` validés en local
- [ ] Versionner les données avec DVC
- [ ] CI : exécuter aussi le test de charge p95 < 150 ms
- [ ] Calibrer les probabilités (Platt / isotone) si l'on veut afficher un
      vrai risque en pourcentage
- [ ] Assistant RAG (bonus) sur les fiches de maintenance

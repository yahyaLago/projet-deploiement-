# Intégration des acquis des TP dans PrediMaint

PrediMaint n'est pas resté au socle « modèle + `/predict` » : chaque TP a laissé
une brique concrète, branchée sur le même fil rouge (prédire le risque de panne
d'un cycle machine, puis aider le responsable de maintenance à décider et à
agir). Ce document dit **où** chaque brique se trouve, **comment** elle a été
adaptée au sujet, et **ce qui le prouve** (test ou mesure).

| TP | Acquis du TP | Dans PrediMaint | Preuve |
|---|---|---|---|
| **TP1** — API et validation | FastAPI documentée, schémas Pydantic stricts, codes d'erreur propres | `POST /predict` avec `SensorReading` (`extra="forbid"`, plages physiques 250–350 K, etc.), `GET /model`, réponses typées, `/docs` OpenAPI. L'API démarre sans modèle : `/health` répond, `/predict` renvoie 503 avec la commande à lancer. | `tests/test_api.py`, `tests/test_schemas.py` ; 422 sur valeur hors bornes ou champ manquant |
| **TP2** — Sécurité et client web | Clé API en en-tête, CORS restreint, client web `fetch` | Clés `X-API-Key` par utilisateur (`PREDIMAINT_API_KEYS`, rôles `technicien`/`admin`, en plus des deux clés historiques) comparées en temps constant (`secrets.compare_digest`) ; quota par utilisateur (`PREDIMAINT_RATE_LIMIT`, 60 req/min, 429 + `Retry-After`) ; `CORSMiddleware` limité aux origines du client local (`PREDIMAINT_CORS_ORIGINS`) ; `web/index.html` : formulaire de prédiction + question à l'assistant, erreurs HTTP lisibles, échappement par `textContent`. | `tests/test_api_plus.py` (CORS autorisé / refusé, 401/429, clés par utilisateur), `tests/test_security.py` (limiteur) ; `test_predict_sans_cle_refuse`, `test_predict_mauvaise_cle_refusee` |
| **TP3** — Interface Streamlit | Application qui parle à l'API par HTTP, sans embarquer le modèle | `ui/app.py` en quatre onglets : **Prédiction** (score, facteurs, mode probable, assistant avec case « LLM local »), **Incident** (message libre → formulaire structuré), **Données** (aperçu AI4I via `/dataset/summary`), **Supervision** (`/health`, `/stats`, `/model`, `/drift`, bouton de réindexation admin). Tous les appels passent par le **client Python** `PrediMaintClient` (`src/predimaint/client.py`, httpx) : URL, clé technicien/admin, délais et traduction des erreurs sont centralisés, et `PrediMaintError` porte le code HTTP et le détail. L'image UI reste sans scikit-learn. | `tests/test_client.py` (transport httpx simulé : chemins, en-têtes, erreurs 403/503, panne réseau), `Dockerfile.ui`, `docker-compose.yml` |
| **TP4** — Paquet Python | Projet installable (`pyproject.toml`), modules importables, scripts d'entrée | Paquet `predimaint` version `1.0.0` (passée à 1.0.0 au TP10), `pip install -e .` (ou `pip install .`), dépendances et extras déclarés (`ui`, `dev`), code rangé par responsabilité (`corpus`, `rag`, `rag_index`, `llm`, `drift`, `monitoring`, `client`, `cli`…). Point d'entrée installé : `predimaint-predict M 298.1 308.6 1551 42.8 0` (`predimaint.cli:main`), qui valide le relevé avec `SensorReading`, charge le bundle (`--model` ou `PREDIMAINT_MODEL_PATH`) et renvoie les codes 0/1/2 ; `--version` affiche la version. Les modules `python -m predimaint.drift`, `rag_index`, `rag_eval`, `llm` et les scripts `scripts/*.py` restent utilisables sans `PYTHONPATH`. | `pyproject.toml`, `tests/test_cli.py`, `tests/test_client.py` ; CI : `predimaint-predict --version`, `pip wheel --no-deps`, smoke test du wheel |
| **TP5** — MLflow et DVC | Traçabilité des runs, versions des données et du modèle | `train.py` journalise paramètres, métriques, baselines et modèle dans MLflow (`mlflow.db`, `mlruns/`). Une **empreinte SHA-256 du contenu du tableau** (`data.empreinte_donnees`) relie chaque run à ses données exactes : elle est écrite dans le bundle (`data_sha256`) et dans les paramètres MLflow. `dvc.yaml` / `dvc.lock` enchaînent `download` (SHA-256 UCI) → `train` → `models/model.joblib` + `reports/metrics.json` ; un stockage distant DVC (`stockage`, `.dvc/config`) permet `dvc push`/`pull`/`status -c`, et le job CI `pipeline-dvc` rejoue `dvc repro`, pousse puis restaure depuis un stockage distant local au runner. L'entraînement calibre les probabilités (Platt par défaut, isotone en option) sur les probabilités hors pli puis choisit le seuil sur les probabilités calibrées. Le bundle contient aussi les statistiques de référence (`mean`, `std`) qui servent à la dérive. | `dvc.yaml`, `dvc.lock`, `.dvc/config`, `reports/metrics.json`, `tests/test_tracking.py` (empreinte stable/sensible, journalisation MLflow simulée), `tests/test_calibration.py` ; rechargement réel `mlflow.sklearn.load_model("runs:/<id>/model")` vérifié à la main sur MLflow 3.18 ; Platt, seuil 0,27, F2 0,853, rappel 0,853, Brier 0,00818 |
| **TP6** — Docker et Compose | Images reproductibles, healthcheck, variables d'environnement | `Dockerfile` (API + fiches embarquées, utilisateur non-root, paquet installé avec `pip install --no-deps .` pour exposer `predimaint-predict`), `Dockerfile.ui` (Streamlit + client `predimaint` installé sans scikit-learn, httpx à la place de requests), `docker-compose.yml` : quatre services — `prepare` (télécharge AI4I vérifié ou bascule sur le synthétique, puis entraîne si `models/model.joblib` manque : clone propre), `api`, `ui` et `web` (poste de quart statique) ; modèle monté en lecture seule pour l'API, `index/` et `logs/` persistants, healthcheck, Ollama hôte via `host.docker.internal`. Sans `.env`, le compose utilise les clés de démonstration ; s'il existe, Compose le lit automatiquement. `.env` et `*.md` de travail exclus du contexte. | CI `image-docker` ; `docker compose up --build` ; `tests/test_prepare.py` (modèle présent, données présentes, téléchargement, repli synthétique) ; smoke tests : `predimaint-predict --version` dans l'image API, `import predimaint.client` et absence de scikit-learn dans l'image UI |
| **TP7** — Monitoring, dérive, CI | Journalisation, compteurs, détection de dérive, chaîne d'intégration et publication d'images | Middleware HTTP (une ligne par requête) et `GET /stats` (requêtes, erreurs 5xx, latences, codes) ; `logs/predictions.jsonl` écrit à chaque prédiction ; `GET /drift` et `python -m predimaint.drift` comparent les relevés reçus (minimum 30) aux moyennes/écarts-types d'entraînement (seuil 0,5 σ, fenêtre `--last`) ; CI GitHub Actions : ruff, pytest, `predimaint-predict --version`, wheel, hit@3, build Docker, fumée `/health`, job `pipeline-dvc` (`dvc repro`, contrôle des métriques, `dvc push`, `dvc status -c`, `dvc pull`), rate limiting par utilisateur (compteur 429 dans `/stats`), test de charge p95 < 150 ms (API lancée avec `PREDIMAINT_RATE_LIMIT=0`), et **publication des images API et UI sur `ghcr.io` pour un tag `v*`** (`permissions: packages: write`). | `tests/test_monitoring.py`, `tests/test_drift.py`, `scripts/load_test.py`, `.github/workflows/projet-ci.yml` (jobs `qualite-et-tests`, `pipeline-dvc`, `image-docker`, `publier-image`, `test-de-charge`) |
| **TP8** — LLM local, embeddings, évaluation | Ollama sans service externe, JSON imposé par schéma, recherche par le sens, morceaux 150/30, hit@3 | `llm.py` : `ollama` (timeout 300 s, température 0), formulaire `Incident` imposé par `format` JSON + `model_validate_json`, deux essais puis erreur 502. `rag_index.py` : morceaux de 150 mots / chevauchement 30, préfixe `document > section` avant embedding, cosinus, enregistrement `index/` (`vecteurs.npy`, `morceaux.jsonl`). `rag_eval.py` + `rag_eval/questions.jsonl` : 17 questions, hit@3. | `tests/test_llm.py`, `tests/test_rag_index.py`, `tests/test_rag_eval.py` ; hit@3 TF-IDF **1,00**, sémantique **1,00** ; extraction réelle 8,7 s |
| **TP9** — Assistant qui cite et refuse | Rôles, fiche confidentielle, filtre d'injection, reindex admin, seuil `SCORE_MIN`, audit | `security.py` : `require_api_key` rend le rôle (`technicien` / `admin`), `require_admin` renvoie 403. `corpus.py` : détection `<!-- acces: admin -->`, retrait des phrases d'injection avant indexation. `rag.py` : masque de rôle **avant** classement, seuil `SCORE_MIN = 0,35`, réponse `PAS_TROUVE` si aucune source, génération LLM uniquement à partir des passages fournis et refus si une citation est inventée. `POST /assistant/reindex` réservé admin. Fiche `docs/fiches/tarifs-pieces.md` visible de l'admin seul. | `tests/test_corpus.py`, `tests/test_assistant_plus.py`, `tests/test_api_plus.py` ; 401 sans clé, 403 technicien, 200 admin ; question tarifs refusée au technicien |
| **TP10** — Mesurer, expliquer, livrer | Coût des erreurs et seuil justifié, explication globale et locale, fiche modèle, tests de comportement, version 1.0.0 | `evaluation.py` : `matrice_confusion`, `metriques`, `cout` (FN × 10 000 DH + FP × 1 500 DH), `seuil_theorique()` (0,130), `meilleur_seuil_par_cout`, `tableau_couts`, CLI `python -m predimaint.evaluation` (AI4I par défaut, `--synthetic` hors ligne, coûts surchargeables). `POST /explain` et `PrediMaintClient.explain` : importance globale (impureté de la forêt) + effet local par retrait à la moyenne (`base_probability`, `contributions`, `residual`, `additive=false`). `docs/adr/009-seuil-par-le-cout.md` justifie le seuil 0,27 (plutôt que 0,31 observé sur le test ou 0,37 sur validation). `docs/model_card.md` : ce que le modèle sait faire, ne sait pas faire, coûts, limites. `config.py` et `pyproject.toml` en version 1.0.0 (tag `v1.0`). | `tests/test_evaluation.py` (coût, seuil théorique, seuil le moins cher), `tests/test_explain.py`, `tests/test_explain_api.py` (cohérence `/predict`/`/explain`, 401/422/503), `tests/test_comportement.py` (direction des 4 capteurs, invariance à l'ordre des champs, machine très usée, rappel >= 0,85 au seuil choisi), `tests/test_model_card.py` (seuil, version, coûts, limites, pas de TODO) |

## Trois idées qui relient les briques

1. **Le mode probable oriente l'assistant.** `/predict` renvoie `likely_mode`
   (règle physique, par exemple TWF au-delà de 200 min d'usure). L'interface
   et le client web pré-remplissent la question et le champ `failure_mode` :
   le score mène à la bonne fiche sans recherche tâtonnante.
2. **La prédiction nourrit la dérive, la dérive interroge le modèle.** Chaque
   `/predict` écrit les capteurs et la sortie dans `logs/predictions.jsonl` ;
   `/drift` relit ce journal et le compare aux statistiques rangées dans le
   bundle `model.joblib`. Aucun fichier séparé à maintenir.
3. **Rien ne casse quand Ollama n'est pas là.** L'index sémantique est
   optionnel, le LLM est un bonus : sans lui, la recherche TF-IDF et l'extrait
   sourcé prennent le relais (`PREDIMAINT_LLM_ENABLED=0` en CI et dans les
   tests). Quand il est là, il ne peut répondre qu'avec les passages fournis
   et ses sources sont vérifiées.

## Mesures réelles (17/12/2026)

- Recherche TF-IDF hors ligne : **hit@3 = 1,00** (17/17), hit@1 = 0,88 (15/17),
  mesuré par `python scripts/eval_rag.py --min-hit3 0.9`.
- Recherche sémantique (`qwen3-embedding:0.6b`, 40 morceaux de 150/30, préfixe
  `document > section`) : **hit@3 = 1,00** (17/17), hit@1 = 0,71 (12/17). Sans
  le préfixe, hit@3 valait 0,94 (une question OSF manquée) : le titre de section
  remet le morceau dans son contexte.
- LLM local (`qwen2.5:1.5b`, CPU) : extraction d'incident en **8,7 s** ;
  rédaction de réponse en **6,0–6,2 s** ; question tarifs refusée au
  technicien, répondue « 38 € la pièce » à l'admin avec source
  `tarifs-pieces.md` ; question hors corpus refusée par `PAS_TROUVE`.
- Calibration (18/12/2026) : Platt retenue par défaut (seuil 0,27, Brier
  0,00818 contre 0,00881 brut, rappel et F2 0,853) ; isotone (Brier 0,00739)
  écartée car son rappel tombe à 0,838 sous le critère 0,85.
- DVC distant (S3 MinIO local, bucket `predimaint-dvc`) : `dvc push`,
  `dvc status -c` puis `dvc pull` après suppression des données, du modèle et
  du cache local ont restauré les deux artefacts depuis MinIO.
- Clés API : `PREDIMAINT_API_KEYS` généré dans `.env` (Yahya, Ahmed et Wenn
  techniciens, Mazine admin) ; vérifié par HTTP : clé générique et clés
  individuelles 200 sur `/predict`, technicien 403 sur `/assistant/reindex`,
  clé absente ou fausse 401.
- Sécurité : clés par utilisateur (`PREDIMAINT_API_KEYS`), quota de 60 req/min
  par défaut, 429 avec `Retry-After` au-delà, sans bloquer les autres clés.
- Coût et seuil (TP10, 24/12/2026) : sur le test AI4I (2 000 cycles, 68
  pannes), coûts 10 000 DH / 1 500 DH, seuil théorique **0,130** ; seuil 0,27
  retenu : 10 FN, 10 FP, **115 000 DH** (rappel 0,853) ; 0,30 : 10 FN, 8 FP,
  112 000 DH ; 0,35 : 11 FN, 7 FP, 120 500 DH ; 0,31 (minimum observé sur le
  test) : 10 FN, 7 FP, 110 500 DH. Sur validation croisée calibrée, le seuil
  F2 est 0,27 (rappel 0,849) et le minimum de coût 0,37 (rappel 0,845, sous le
  critère 0,85) : le seuil 0,27 est conservé (ADR 009).
- Explication (TP10) : importance globale de la forêt (`rotational_speed_rpm`
  0,201, `torque_nm` 0,191, `power_w` 0,185, `tool_wear_min` 0,134,
  `wear_torque` 0,121, …) ; pour une machine usée et surchargée (300 K / 302 K
  / 1 200 tr/min / 70 N·m / 240 min), `/explain` donne 0,8694 avec
  `wear_torque` +0,4017, `torque_nm` +0,3132, `rotational_speed_rpm` +0,1218,
  `tool_wear_min` +0,1041, `residual` −0,0624 (`additive=false`).
- Suite de tests : **214 passed** (dont 33 nouveaux tests TP10 : 8 coût/seuil, 8 explication, 7 API `/explain`, 4 comportement, 6 fiche modèle), sans réseau,
  sans Ollama, sans le vrai CSV ; `ruff check src ui tests scripts` : aucun
  avertissement.
- Paquet : wheel `predimaint-1.0.0-py3-none-any.whl` construit avec
  `pip wheel --no-deps`, installé dans un venv neuf, `predimaint-predict
  --version` puis une prédiction réelle exécutés avec le modèle du projet.
- Images Docker reconstruites après l'ajout du client : l'image API expose
  `predimaint-predict`, l'image UI importe `predimaint.client` sans embarquer
  scikit-learn ; fumée API validée (`/health`, `/predict`, `/assistant`).
- UI Streamlit exécutée via `streamlit.testing` contre une API locale : zéro
  exception, erreurs affichées proprement quand l'API est arrêtée.
- Le test de charge `/predict` reste à **p95 = 66,8 ms** pour 100 requêtes
  (critère 150 ms) : les ajouts ne touchent pas le chemin de prédiction.
- Machine propre (v1.0.1) : `python -m predimaint.prepare` sur un clone sans
  modèle ni CSV télécharge AI4I (SHA-256 vérifiée), retombe sur le jeu
  synthétique sans réseau puis entraîne dans `models/` ; `docker compose
  config` valide les quatre services (`prepare`, `api`, `ui`, `web`) sans
  `.env` obligatoire ; `tests/test_prepare.py` (5 tests) couvre les quatre
  chemins.

## Ce qui reste volontairement hors périmètre

- Stockage DVC S3 **local** (MinIO, `docker-compose.storage.yml`, bucket
  `predimaint-dvc`) : c'est un vrai stockage objet S3 avec `dvc-s3`, mais il
  tourne sur ce poste ; pour un partage entre plusieurs machines, il faut
  exposer MinIO/S3 sur le réseau et adapter `endpointurl` via
  `dvc remote modify --local stockage ...`. La CI déclare un remote local
  dédié au runner (`stockage-ci`).
- Pas de TLS ni d'annuaire de comptes : les clés par utilisateur restent des
  secrets d'environnement et le limiteur de débit vit en mémoire, par processus
  (remis à zéro au redémarrage ; pour plusieurs workers, prévoir Redis ou un
  reverse proxy). C'est dit dans les limites de l'étude de conception.
- L'index sémantique n'est pas versionné dans Git (`index/` est ignoré) : il
  se reconstruit avec `python -m predimaint.rag_index` ou le bouton admin, et
  la CI valide la recherche TF-IDF qui ne dépend de rien.
- **Publication ghcr (TP7)** : le job `publier-image` ne s'exécute que sur un
  tag `v*`. Les tags `v1.0` (projet) et `v1.0.0` (TP10) sont poussés : le run
  `Projet - CI` du tag `v1.0` est vert (tests, DVC, build, charge et
  publication) ; celui du tag `v1.0.0`, lancé simultanément sur le même commit,
  a échoué une première fois à la publication (conflit de création des
  packages) avant de passer au vert après relance du tag. Les images sont donc
  publiées : `ghcr.io/yahyaLago/predimaint:v1.0`, `ghcr.io/yahyaLago/predimaint:v1.0.0`,
  `ghcr.io/yahyaLago/predimaint-ui:v1.0` et `ghcr.io/yahyaLago/predimaint-ui:v1.0.0`.
  Le tag **`v1.0.1`** publie les images à jour (interface actuelle sans
  redondance, rôles, service `prepare`) sans déplacer les tags existants :
  `ghcr.io/yahyaLago/predimaint:v1.0.1` et
  `ghcr.io/yahyaLago/predimaint-ui:v1.0.1`.
  Pour MaintAI (TP10), le package `ghcr.io/yahyaLago/maintai` existe déjà
  (`v0.5.0`, `v0.5.1`, poussés depuis un autre dépôt) et le `GITHUB_TOKEN` de
  ce dépôt y est refusé en `permission_denied: write_package` : l'image est
  construite et testée par la CI, mais pas publiée tant que le package n'est
  pas rattaché au dépôt ou qu'un jeton `write:packages` n'est pas utilisé.
- **TP8, exercice « deux PC »** : non réalisé ici (un seul poste disponible).
  La mesure a été faite sur un PC avec Ollama local ; le protocole de mesure
  distante est décrit dans le compte rendu, et l'API accepte `PREDIMAINT_LLM_URL`
  pour pointer vers un autre poste.
- **Exercices non transposables tels quels** : les TP sont des exercices
  guidés ; PrediMaint en reprend les mécanismes sur son propre jeu et son propre
  corpus, pas les notebooks d'exemple.

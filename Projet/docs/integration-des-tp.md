# Intégration des acquis des TP dans PrediMaint

PrediMaint n'est pas resté au socle « modèle + `/predict` » : chaque TP a laissé
une brique concrète, branchée sur le même fil rouge (prédire le risque de panne
d'un cycle machine, puis aider le responsable de maintenance à décider et à
agir). Ce document dit **où** chaque brique se trouve, **comment** elle a été
adaptée au sujet, et **ce qui le prouve** (test ou mesure).

| TP | Acquis du TP | Dans PrediMaint | Preuve |
|---|---|---|---|
| **TP1** — API et validation | FastAPI documentée, schémas Pydantic stricts, codes d'erreur propres | `POST /predict` avec `SensorReading` (`extra="forbid"`, plages physiques 250–350 K, etc.), `GET /model`, réponses typées, `/docs` OpenAPI. L'API démarre sans modèle : `/health` répond, `/predict` renvoie 503 avec la commande à lancer. | `tests/test_api.py`, `tests/test_schemas.py` ; 422 sur valeur hors bornes ou champ manquant |
| **TP2** — Sécurité et client web | Clé API en en-tête, CORS restreint, client web `fetch` | Clé `X-API-Key` comparée en temps constant (`secrets.compare_digest`) ; `CORSMiddleware` limité aux origines du client local (`PREDIMAINT_CORS_ORIGINS`) ; `web/index.html` : formulaire de prédiction + question à l'assistant, erreurs HTTP lisibles, échappement par `textContent`. | `tests/test_api_plus.py` (CORS autorisé / refusé) ; `test_predict_sans_cle_refuse`, `test_predict_mauvaise_cle_refusee` |
| **TP3** — Interface Streamlit | Application qui parle à l'API par HTTP, sans embarquer le modèle | `ui/app.py` en quatre onglets : **Prédiction** (score, facteurs, mode probable, assistant avec case « LLM local »), **Incident** (message libre → formulaire structuré), **Données** (aperçu AI4I via `/dataset/summary`), **Supervision** (`/health`, `/stats`, `/model`, `/drift`, bouton de réindexation admin). L'image UI reste sans scikit-learn. | `Dockerfile.ui`, `docker-compose.yml` ; `/dataset/summary` testé |
| **TP4** — Paquet Python | Projet installable (`pyproject.toml`), modules importables, scripts d'entrée | Paquet `predimaint` version `0.2.0`, `pip install -e .`, code rangé par responsabilité (`corpus`, `rag`, `rag_index`, `llm`, `drift`, `monitoring`…), CLI `python -m predimaint.drift`, `python -m predimaint.rag_index`, `python -m predimaint.rag_eval`, `python -m predimaint.llm`, et scripts `scripts/*.py` lançables sans `PYTHONPATH`. | `pyproject.toml`, `scripts/eval_rag.py` ; 134 tests |
| **TP5** — MLflow et DVC | Traçabilité des runs, versions des données et du modèle | `train.py` journalise paramètres, métriques, baseline et modèle dans MLflow (`mlflow.db`, `mlruns/`) ; `dvc.yaml` / `dvc.lock` enchaînent `download` (SHA-256 UCI) → `train` → `models/model.joblib` + `reports/metrics.json`. Le bundle contient aussi les statistiques de référence (`mean`, `std`) qui servent à la dérive. | `dvc.yaml`, `dvc.lock`, `reports/metrics.json` ; seuil 0,31, F2 0,858, rappel 0,853 |
| **TP6** — Docker et Compose | Images reproductibles, healthcheck, variables d'environnement | `Dockerfile` (API + fiches embarquées, utilisateur non-root, `PYTHONPATH=/app/src`), `Dockerfile.ui` (Streamlit seul), `docker-compose.yml` : API + UI, `env_file`, modèle monté en lecture seule, `index/` et `logs/` persistants, healthcheck, Ollama hôte via `host.docker.internal`. `.env` et `*.md` de travail exclus du contexte. | CI `image-docker` ; `docker compose up --build` |
| **TP7** — Monitoring, dérive, CI | Journalisation, compteurs, détection de dérive, chaîne d'intégration | Middleware HTTP (une ligne par requête) et `GET /stats` (requêtes, erreurs 5xx, latences, codes) ; `logs/predictions.jsonl` écrit à chaque prédiction ; `GET /drift` et `python -m predimaint.drift` comparent les 30+ derniers relevés aux moyennes/écarts-types d'entraînement (seuil 0,5 σ, fenêtre `--last`) ; CI GitHub Actions : ruff, pytest, hit@3, build Docker, fumée `/health`, test de charge p95 < 150 ms. | `tests/test_monitoring.py`, `tests/test_drift.py`, `scripts/load_test.py`, `.github/workflows/projet-ci.yml` |
| **TP8** — LLM local, embeddings, évaluation | Ollama sans service externe, JSON imposé par schéma, recherche par le sens, morceaux 150/30, hit@3 | `llm.py` : `ollama` (timeout 300 s, température 0), formulaire `Incident` imposé par `format` JSON + `model_validate_json`, deux essais puis erreur 502. `rag_index.py` : morceaux de 150 mots / chevauchement 30, préfixe `document > section` avant embedding, cosinus, enregistrement `index/` (`vecteurs.npy`, `morceaux.jsonl`). `rag_eval.py` + `rag_eval/questions.jsonl` : 17 questions, hit@3. | `tests/test_llm.py`, `tests/test_rag_index.py`, `tests/test_rag_eval.py` ; hit@3 TF-IDF **1,00**, sémantique **1,00** ; extraction réelle 8,7 s |
| **TP9** — Assistant qui cite et refuse | Rôles, fiche confidentielle, filtre d'injection, reindex admin, seuil `SCORE_MIN`, audit | `security.py` : `require_api_key` rend le rôle (`technicien` / `admin`), `require_admin` renvoie 403. `corpus.py` : détection `<!-- acces: admin -->`, retrait des phrases d'injection avant indexation. `rag.py` : masque de rôle **avant** classement, seuil `SCORE_MIN = 0,35`, réponse `PAS_TROUVE` si aucune source, génération LLM uniquement à partir des passages fournis et refus si une citation est inventée. `POST /assistant/reindex` réservé admin. Fiche `docs/fiches/tarifs-pieces.md` visible de l'admin seul. | `tests/test_corpus.py`, `tests/test_assistant_plus.py`, `tests/test_api_plus.py` ; 401 sans clé, 403 technicien, 200 admin ; question tarifs refusée au technicien |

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
- Suite de tests : **134 passed** en ~4 s, sans réseau, sans Ollama, sans le
  vrai CSV ; `ruff check src ui tests scripts` : aucun avertissement.
- Le test de charge `/predict` reste à **p95 = 66,8 ms** pour 100 requêtes
  (critère 150 ms) : les ajouts ne touchent pas le chemin de prédiction.

## Ce qui reste volontairement hors périmètre

- Pas de stockage DVC distant ni de rejeu DVC en CI (le cache reste local).
- Pas de TLS, de comptes individuels ni de rate limiting : deux clés
  d'environnement suffisent pour le niveau du projet, et c'est dit dans les
  limites de l'étude de conception.
- L'index sémantique n'est pas versionné dans Git (`index/` est ignoré) : il
  se reconstruit avec `python -m predimaint.rag_index` ou le bouton admin, et
  la CI valide la recherche TF-IDF qui ne dépend de rien.

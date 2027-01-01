# Préparer la soutenance — PrediMaint

**Séance 13 :** 8 minutes de démonstration en direct, 5 minutes de questions
(au moins une par membre), 2 minutes de transition. Chaque membre doit savoir
expliquer **tout** le module (séances 1 à 12), pas seulement sa partie.

## 1. Scénario de démonstration (8 minutes)

| Temps | Qui | Ce qui est montré | Ce que le public doit retenir |
|---|---|---|---|
| 0:00–0:40 | Responsable (ou n'importe qui) | Le problème : une panne coûte 10 000 DH, une fausse alerte 1 500 DH ; il faut alerter au bon moment. Poste de quart ouvert : page d'accueil publique (hero, étapes Relever → Comparer → Décider) | Le projet est un outil d'aide à la décision, pas un arrêt automatique |
| 0:40–2:00 | Membre 1 | Console onglet **Prédiction** : cas normal (`M`, 298,1 K / 308,6 K / 1 551 tr/min / 42,8 N·m / 0 min) → risque faible ; cas risqué (`M`, 300 K / 311 K / 1 300 tr/min / 65 N·m / 230 min) → 93,2 %, mode probable TWF (même exemple « Outil usé » dans le poste de quart) | Le modèle transforme 6 capteurs en probabilité de panne et niveau d'alerte |
| 2:00–3:00 | Membre 1 | `POST /explain` dans `/docs` avec un relevé usé (`L`, 300/302 K, 1 200 tr/min, 70 N·m, 240 min) → 0,8694, `wear_torque` en tête, `additive: false` | On explique **pourquoi** le modèle alerte, sans prétendre à une causalité physique |
| 3:00–4:10 | Membre 2 | Onglet **Assistant** : question HDF → réponse avec sources ; question tarif avec clé technicien → refus `PAS_TROUVE` ; même question avec clé admin → « 38 € la pièce », source `tarifs-pieces.md` | Le RAG cite ses sources, refuse hors corpus et respecte les rôles |
| 4:10–5:00 | Membre 2 | `POST /incident` avec un message libre → incident JSON validé (ou `PREDIMAINT_LLM_ENABLED=0` → 503 expliqué, repli assumé) | Le LLM est local et optionnel ; le service reste utilisable sans lui |
| 5:00–6:00 | Membre 3 | `python -m predimaint.evaluation` : tableau des seuils, seuil 0,27 retenu, 115 000 DH sur 2 000 cycles (10 FN, 10 FP) ; ADR 009 | Le seuil n'est pas choisi sur le F1 mais sur le coût et le critère de rappel ≥ 0,85 |
| 6:00–6:40 | Membre 3 | Fiche du modèle `docs/model_card.md` : ce qu'il sait faire, ce qu'il ne sait pas faire, limites | On annonce les limites avant qu'on nous les demande |
| 6:40–7:20 | Membre 4 | Onglet **Supervision** : compteurs, latence, dérive ; `GET /health` ; clé refusée sans en-tête (401) | Le service est supervisé, sécurisé et testé (214 tests hors ligne, ruff, CI) |
| 7:20–8:00 | Membre 4 | Schéma du workflow : données → DVC/MLflow → modèle → API Docker → UI ; tags `v1.0`, `v1.0.0`, `v1.0.1` et images ghcr | Le projet est reproductible et livré (tag `v1.0.1`, CI verte) |

**Conseils :** préparer les deux relevés et la question tarifaire à l'avance
(pas de saisie improvisée) ; garder `/docs` ouvert dans un onglet ; lancer
`docker compose up` (ou `docker compose pull && docker compose up` pour les
images `v1.0.1`) avant la séance ; ne jamais lire la clé de démonstration à
voix haute ni l'écrire dans le rapport. Le support de présentation complet
(diapositives, notes, réponses courtes) est dans
[`presentation.md`](presentation.md).

## 2. Plan de secours

- **Ollama absent ou en échec** : `PREDIMAINT_LLM_ENABLED=0` ; l'assistant
  répond en TF-IDF extractif avec sources, `/incident` renvoie 503 (expliquer
  que le LLM est optionnel). Le reste (prédiction, `/explain`, coût, supervision)
  fonctionne.
- **Réseau absent** : tout tourne en local ; ne pas dépendre de GitHub pendant
  la démo (garder une capture du run CI vert et des images ghcr).
- **Docker indisponible** : lancer `uvicorn predimaint.api:app --port 8000` et
  `streamlit run ui/app.py` depuis le venv local.
- **Modèle absent** : `python scripts/train.py --synthetic` (ou `dvc repro` si
  les données sont là) avant la démonstration.
- **Port déjà pris** : changer le port (`--port 8001`, Streamlit
  `--server.port 8502`) ou arrêter le service qui occupe 8000/8501.

## 3. Questions probables, et où trouver la réponse

| Séance | Thème | Réponse à préparer dans PrediMaint | Où c'est écrit |
|---|---|---|---|
| 1 | Du modèle à l'application | cycle de vie : données AI4I → features → forêt → calibration Platt → seuil → bundle `model.joblib` → API | `docs/comprendre-le-projet.md` étapes 0–2, `docs/etude-de-conception.md` §5 |
| 2 | Outils, critères, IA responsable | critères d'acceptation (rappel ≥ 0,85, F2 ≥ 0,80, gain F2 ≥ +0,25, p95 < 150 ms) et risques (faux négatif critique, données non personnelles, fiche tarifs confidentielle) | `docs/etude-de-conception.md` §5.3 et §8 |
| 3 | Conception, entraîner, comparer | baseline logistique (F2 0,499) vs forêt (0,853), découpage 80/20 stratifié, choix du seuil sur validation | `docs/etude-de-conception.md` §5.1–5.4 |
| 4 | Git, HTTP, REST, FastAPI | une route (`POST /predict`), codes 200/401/422/503, contrat `SensorReading` (`extra="forbid"`, plages physiques) | `Projet/src/predimaint/api.py`, `schemas.py`, `/docs` |
| 5 | Tester, sécuriser, appeler l'API | clé `X-API-Key` en temps constant, rôles, rate limiting 429 + `Retry-After`, clients Python/CLI/web | `security.py`, `client.py`, `tests/test_security.py` |
| 6 | Interface et package | Streamlit 4 onglets, `pyproject.toml`, `pip install -e .`, commande `predimaint-predict` | `ui/app.py`, `pyproject.toml`, `tests/test_package.py` |
| 7 | MLflow et DVC | run `rf-1.0.0` (params, métriques, empreinte SHA-256 des données), `dvc repro`, `dvc push/pull` vers MinIO local | `train.py`, `dvc.yaml`, `docs/adr/000-modele.md`, `mlruns/` |
| 8 | Docker et Compose | deux images (API, UI), healthcheck, volumes `models/` (ro), `index/`, `logs/`, `.env` hors image, Ollama via `host.docker.internal` | `Dockerfile`, `Dockerfile.ui`, `docker-compose.yml`, `README.md` |
| 9 | CI/CD, déploiement, surveillance | workflow `projet-ci.yml` (ruff, pytest, wheel, hit@3, DVC, build, charge, ghcr sur tag), `/stats`, `/drift` | `.github/workflows/projet-ci.yml`, `monitoring.py` |
| 10 | LLM, sortie structurée, embeddings | faux LLM dans les tests, schéma JSON + Pydantic, hit@3 TF-IDF 1,00 et sémantique 1,00 | `llm.py`, `tests/test_llm.py`, `reports/rag_metrics_*.json` |
| 11 | RAG, citations, défense | rôles avant classement, filtre d'injection, `SCORE_MIN = 0,35`, refus `PAS_TROUVE`, sources vérifiées, reindex admin | `rag.py`, `corpus.py`, ADR 001, `tests/test_corpus.py` |
| 12 | Mesurer, expliquer, documenter | seuil 0,27 justifié par le coût (ADR 009), `/explain`, fiche du modèle, 214 tests hors ligne | ce document, `docs/model_card.md`, `docs/adr/009-seuil-par-le-cout.md` |

## 4. À vérifier la veille

- [ ] `git checkout v1.0.1` (ou `main`) et `docker compose up --build`
      fonctionne sur une machine propre (service `prepare` : téléchargement
      vérifié ou repli synthétique, puis entraînement) ; copies des images
      publiées `ghcr.io/yahyalago/predimaint:v1.0.1` et `predimaint-ui:v1.0.1`.
- [ ] Poste de quart (`http://localhost:5500`) = page d'accueil publique
      (parcours, comparateur, cinq mécanismes) ; console (`http://localhost:8501`)
      = poste opérationnel (Prédiction, Incident, Données, Supervision).
- [ ] Scénario déroulé en entier au moins une fois, chronomètre en main.
- [ ] Clé technicien et clé admin disponibles séparément (jamais dans le rapport).
- [ ] Captures de secours : run CI vert, image ghcr, tableau `predimaint.evaluation`,
      réponse `/explain`, fiche du modèle.
- [ ] Chaque membre sait répondre à au moins une question de chaque séance.

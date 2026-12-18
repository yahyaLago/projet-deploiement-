# PrediMaint — l'histoire complète : du capteur à la décision

Ce document raconte **tout** PrediMaint, de bout en bout : pourquoi le projet
existe, ce qui se passe quand une machine envoie ses mesures, comment chaque
technologie intervient, et comment le groupe l'a construit au fil des TP.
Il complète les documents techniques ([étude de conception](etude-de-conception.md),
[intégration des TP](integration-des-tp.md)) par une lecture « histoire et
workflow », accessible sans entrer dans le code.

---

## 1. En une phrase

**PrediMaint transforme six mesures d'un cycle machine en une probabilité de
panne, un niveau d'alerte et une piste de diagnostic, puis aide le personnel de
maintenance à trouver la bonne procédure grâce à un assistant documentaire
sourcé — sans jamais déclencher d'arrêt automatique.**

---

## 2. Le décor : pourquoi ce projet ?

Dans un atelier, une machine tombe en panne sans prévenir : usure d'outil trop
avancée, dissipation thermique insuffisante, surcharge, puissance anormale…
Quand la panne arrive, elle coûte cher en arrêt de production et en pièces.

Le sujet n° 1 du module demande de construire un outil qui :

1. prend les relevés de capteurs d'un cycle machine
   (températures air et processus, vitesse de rotation, couple, usure d'outil,
   type de produit) ;
2. estime la **probabilité de panne** de ce cycle ;
3. affiche cette probabilité avec un **niveau d'alerte** lisible ;
4. reste une **aide à la décision** : c'est un humain qui décide d'arrêter ou
   non la machine.

Le groupe a choisi le jeu **AI4I 2020** (UCI) : 10 000 cycles, 6 colonnes de
capteurs, une cible `Machine failure` (0/1) et environ **3,4 % de pannes**.
C'est un jeu déséquilibré : rater une panne coûte plus cher qu'une fausse
alerte, d'où le choix de la métrique **F2** (le rappel compte deux fois plus que
la précision) et d'un seuil orienté rappel.

### Les utilisateurs visés

| Rôle | Ce qu'il fait | Ce qu'il voit |
|---|---|---|
| **Technicien de maintenance** | Saisit un relevé, lit le score, interroge l'assistant, déclare un incident | Fiches de panne (TWF, HDF, PWF, OSF, RNF) et procédures |
| **Administrateur / responsable** | Tout ce que fait le technicien + gère la documentation | En plus : fiche `tarifs-pieces.md`, reindexation de l'assistant |
| **Superviseur** | Regarde l'état du service, les compteurs, la dérive | `/health`, `/stats`, `/model`, `/drift` |

---

## 3. Les briques du système (vue d'ensemble)

```mermaid
flowchart LR
    subgraph Clients["Côté utilisateur"]
        UI["Interface Streamlit\nui/app.py"]
        WEB["Client web statique\nweb/index.html"]
        CLI["Terminal\npredimaint-predict"]
    end

    subgraph Service["Service PrediMaint"]
        API["API FastAPI\npredict · assistant · incident\nstats · drift · model"]
        MOD["Modèle RandomForest\nmodels/model.joblib"]
        RAG["Assistant documentaire\nTF-IDF + index sémantique + LLM"]
        LOG["Journal\nlogs/predictions.jsonl"]
        IDX["Index sémantique\nindex/"]
    end

    subgraph Externe["Poste / réseau interne (optionnel)"]
        OLLAMA["Ollama\nqwen2.5:1.5b\nqwen3-embedding:0.6b"]
    end

    UI -->|"httpx via PrediMaintClient"| API
    WEB -->|"fetch + X-API-Key"| API
    CLI -->|"joblib, sans API"| MOD
    API --> MOD
    API --> RAG
    API --> LOG
    RAG --> IDX
    RAG -.->|"si actif"| OLLAMA
    API -.->|"si actif"| OLLAMA
```

- **Un seul service central** : l'API FastAPI expose tout et journalise tout.
- **L'interface ne calcule rien** : elle affiche ce que l'API renvoie.
- **Ollama est un bonus** : sans lui, la prédiction et l'assistant TF-IDF
  fonctionnent à 100 % hors ligne.
- **Un seul artefact modèle** : `models/model.joblib` contient le modèle, le
  seuil, les variables, les métriques et les statistiques de référence.

---

## 4. Comment on a fait : l'histoire de la construction

Le projet n'a pas été écrit d'un bloc. Il s'est construit TP après TP, chaque
acquis venant se brancher sur le fil rouge « prédire puis aider à décider ».

1. **Le socle (TP1–TP2).** Choix du jeu AI4I, première API FastAPI avec
   validation Pydantic stricte (`SensorReading`), clé `X-API-Key` comparée en
   temps constant, CORS restreint et client web statique `web/index.html`.
2. **Le modèle et sa mesure (TP0/TP5).** Trois modèles comparés : classe
   majoritaire, régression logistique sur capteurs bruts, forêt aléatoire sur
   variables enrichies. Le seuil est choisi par validation croisée sur le jeu
   d'entraînement, jamais sur le test. MLflow garde la trace des runs (avec
   l'empreinte SHA-256 des données), DVC versionne la chaîne données → modèle.
3. **L'industrialisation (TP3, TP4, TP6).** Interface Streamlit sur quatre
   onglets, paquet Python installable (`pyproject.toml`, wheel, commande
   `predimaint-predict`), deux images Docker séparées (API / UI) et un
   `docker-compose.yml` avec healthcheck et volumes.
4. **Le bonus documentaire et la supervision (TP7–TP9).** Assistant
   documentaire sur six fiches de maintenance (TF-IDF hors ligne, embeddings
   Ollama optionnels, rédaction LLM locale avec citations vérifiées), rôles
   technicien/admin, fiche tarifaire réservée, filtre d'injection, formulaire
   d'incident extrait par LLM, compteurs `/stats`, journal des prédictions et
   détection de dérive.
5. **L'audit final.** Relecture TP par TP, ajout du client Python partagé
   `PrediMaintClient` (httpx) utilisé par l'UI, de la commande
   `predimaint-predict`, de l'empreinte des données dans le bundle et MLflow,
   du job de publication ghcr sur tag, et mise à jour de la documentation.

Tout a été versionné sur Git (`main`), vérifié par `ruff` et **151 tests pytest
hors ligne**, et validé par la CI GitHub Actions.

---

## 5. Le workflow complet, étape par étape

### Étape 0 — Préparation du poste

```bash
cd Projet
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .
copy .env.example .env      # puis changer les deux clés
```

`Ollama` est optionnel : s'il tourne en local avec `qwen2.5:1.5b` (rédaction et
extraction d'incident) et `qwen3-embedding:0.6b` (recherche sémantique), ces
fonctions s'activent ; sinon tout reste en TF-IDF extractif. Pour forcer le
mode 100 % hors ligne : `PREDIMAINT_LLM_ENABLED=0`.

### Étape 1 — Les données entrent par DVC

`dvc repro` rejoue la chaîne `download` → `train` :

1. `scripts/download_data.py` télécharge le CSV AI4I depuis l'UCI et vérifie
   son empreinte SHA-256. Le fichier est rangé dans `data/raw/` (hors Git).
2. DVC note dans `dvc.lock` l'empreinte des entrées et des sorties : on sait
   toujours quel CSV et quel code ont produit le modèle.

Sans réseau, un générateur synthétique (`make_synthetic`) permet de faire
tourner les tests et la CI.

### Étape 2 — L'entraînement produit un bundle unique

`src/predimaint/train.py` fait, dans l'ordre :

1. calcule l'**empreinte SHA-256 du tableau** (`data.empreinte_donnees`) ;
2. découpe les données en 80 % entraînement / 20 % test, de façon stratifiée ;
3. construit les variables enrichies (`features.py`) :
   - `temp_diff_k` = température processus − température air ;
   - `power_w` = couple × vitesse angulaire ;
   - `wear_torque` = usure × couple (signal fort pour la surcharge) ;
   - `type_M`, `type_H` (one-hot, référence `L`) ;
4. entraîne une **régression logistique** sur capteurs bruts (baseline) et une
   **forêt aléatoire** (300 arbres, `min_samples_leaf=2`,
   `class_weight="balanced_subsample"`) sur les variables enrichies ;
5. choisit le seuil de décision par validation croisée 5 plis sur
   l'entraînement (F2 maximal) → **seuil 0,31** ;
6. évalue sur le jeu de test isolé ;
7. écrit `models/model.joblib` avec modèle, seuil, variables, métriques,
   importances, moyennes/écarts-types de référence (pour la dérive), version,
   date et `data_sha256` ;
8. journalise le tout dans MLflow (`mlflow.db`, `mlruns/`) : paramètres (dont
   l'empreinte des données), métriques, baselines et modèle sérialisé.

Résultat mesuré sur AI4I (8 000 cycles d'entraînement, 2 000 de test) :

| Indicateur | Valeur | Lecture |
|---|---|---|
| Rappel | **0,853** | 85 % des pannes réelles sont détectées |
| F2 | **0,858** | objectif principal, orienté rappel |
| Précision | 0,879 | peu de fausses alertes |
| Taux de fausses alertes | 0,41 % | 8 faux positifs sur 2 000 cycles |
| Brier | 0,0088 | bonne séparation globale, probabilités non calibrées |
| Gain de F2 vs logistique | +0,359 | l'ingénierie des variables apporte beaucoup |

### Étape 3 — L'API démarre (même sans modèle ni Ollama)

`uvicorn predimaint.api:app --port 8000` lance le service. Au démarrage :

- le modèle est chargé s'il existe ; sinon l'API reste debout, `/health`
  répond `model_loaded: false` et `/predict` renvoie **503** avec la commande
  à lancer ;
- les fiches de `docs/fiches/` sont lues et indexées en TF-IDF (hors ligne) ;
- si `index/` contient un index sémantique, il est chargé ;
- chaque requête HTTP traverse un middleware qui incrémente les compteurs et
  écrit une ligne de journal (méthode, chemin, code, durée).

### Étape 4 — Le parcours d'une prédiction

Exemple concret : un technicien saisit un relevé `M, 298,1 K, 308,6 K,
1551 tr/min, 42,8 N·m, 0 min`.

```mermaid
sequenceDiagram
    participant T as Technicien
    participant C as UI / client
    participant A as API FastAPI
    participant M as RandomForest
    participant J as logs/predictions.jsonl

    T->>C: saisit le relevé
    C->>A: POST /predict + X-API-Key
    A->>A: validation Pydantic (bornes physiques, champs stricts)
    A->>A: calcul des variables dérivées
    A->>M: predict_proba
    M-->>A: probabilité de panne
    A->>A: comparaison au seuil 0,31, niveau d'alerte,<br/>mode probable (règles physiques), facteurs contributifs
    A->>J: ajoute le relevé et le résultat (sans clé ni donnée personnelle)
    A-->>C: score, décision, alerte, mode, facteurs
    C-->>T: affiche le résultat et pré-remplit l'assistant
```

Points importants :

- **Validation** : un champ manquant, un champ inconnu ou une valeur hors
  bornes (température < 250 K, vitesse > 10 000 tr/min…) → **422**.
- **Clé absente ou fausse** → **401** ; clé technicien valide → autorisé.
- **Décision** : `prediction = 1` si la probabilité dépasse 0,31. Le niveau
  d'alerte vaut `low` sous la moitié du seuil, `medium` ensuite, `high` au-delà.
- **Mode probable** (`likely_mode`) : ce n'est pas le modèle qui le donne, mais
  des règles physiques (usure ≥ 200 min → TWF ; écart thermique faible et
  vitesse basse → HDF ; puissance hors plage → PWF ; usure × couple > 11 000 →
  OSF). Il sert uniquement à orienter l'assistant vers la bonne fiche.
- **Facteurs contributifs** : approximation lisible (importance globale × écart
  standardisé), pas SHAP.
- **Journalisation** : chaque prédiction alimente la dérive ; si le journal est
  inaccessible, la prédiction est quand même servie.

### Étape 5 — Le parcours d'une question à l'assistant

Le technicien demande par exemple : « Que faire en cas de surchauffe ? » ou
« Combien coûte un roulement 6205 ? ».

1. **Authentification** : la clé donne le rôle (`technicien` ou `admin`).
2. **Recherche** :
   - en **TF-IDF** (toujours disponible, hors ligne) : découpage des fiches en
     passages, score lexical, filtrage sur le mode de panne détecté dans la
     question (TWF, HDF, PWF, OSF, RNF) ;
   - en **sémantique** si l'index Ollama est présent : morceaux de 150 mots
     avec 30 mots de chevauchement, préfixe `document > section` avant
     embedding, similarité cosinus, seuil `SCORE_MIN = 0,35`.
3. **Masquage par rôle AVANT le classement** : un technicien ne voit jamais la
   fiche `tarifs-pieces.md` (`<!-- acces: admin -->`), ni son contenu ni son
   score.
4. **Filtre d'injection** : les phrases du type « ignore toutes les consignes »
   sont retirées du corpus avant l'indexation.
5. **Génération optionnelle** : si le LLM local est actif et demandé, il ne
   reçoit que les passages trouvés, entre balises `<document>`, comme des
   données — jamais comme des ordres.
6. **Vérification des citations** : chaque source citée par le LLM doit exister
   dans les passages fournis ; sinon la réponse est refusée.
7. **Refus** : sous le seuil, sans mot connu, ou hors corpus → `PAS_TROUVE`,
   `refused: true`, `sources: []`. Le message est explicite.

Exemple mesuré : à la question sur le prix d'un roulement, un technicien reçoit
un refus (la fiche tarifaire est invisible) ; un admin reçoit « 38 € la pièce »
avec la source `tarifs-pieces.md`. Une question hors corpus (recette de tarte)
est refusée avec `PAS_TROUVE`.

**Reindexation** : `POST /assistant/reindex` est réservé à l'admin (403 pour un
technicien). Il recharge les fiches, reconstruit l'index TF-IDF et, si Ollama
répond, l'index sémantique enregistré dans `index/`. Si Ollama manque, le
TF-IDF est quand même rechargé et l'erreur est rendue à l'admin.

### Étape 6 — Le parcours d'un incident

Le technicien écrit un message libre : « La presse 3 chauffe, 85 °C, et vibre
fort depuis ce matin. »

1. `POST /incident` envoie le message au LLM local avec un **schéma JSON
   imposé** (`format`) : machine, symptôme, urgence 1–3, température éventuelle,
   mode, description.
2. La réponse est validée par Pydantic (`Incident`).
3. En cas de JSON non conforme, le LLM a **deux essais** ; sinon l'API répond
   **502**. Sans LLM activé → **503**.
4. Résultat réel avec `qwen2.5:1.5b` (Ollama sur CPU, ~8,7 s) :
   `{"machine": "Presse 3", "symptome": "surchauffe", "urgence": 2,
   "temperature_c": 85.0}`.

### Étape 7 — Supervision et dérive

- `GET /stats` : nombre de requêtes, erreurs 5xx, latence moyenne/max,
  répartition par code HTTP depuis le démarrage.
- `GET /model` : seuil, métriques, date d'entraînement, variables.
- `GET /dataset/summary` : aperçu AI4I (lignes, taux de panne, moyennes/min/max,
  5 exemples) pour l'onglet Données.
- `GET /drift` et `python -m predimaint.drift` : comparent les derniers relevés
  de `logs/predictions.jsonl` aux moyennes/écarts-types d'entraînement rangés
  dans le bundle. Il faut au moins 30 relevés (`suffisant: false` avant) ;
  au-delà de 0,5 σ d'écart, la variable est signalée en dérive. Options :
  `--last 100`, `--limit 0.5`.

### Étape 8 — L'interface et les clients

- **`ui/app.py` (Streamlit)** : quatre onglets.
  - *Prédiction* : formulaire, score, seuil, alerte, facteurs, mode probable,
    et question pré-remplie à l'assistant (case « LLM local »).
  - *Incident* : message libre → formulaire structuré.
  - *Données* : aperçu AI4I.
  - *Supervision* : `/health`, `/stats`, `/model`, `/drift`, reindexation admin.
  Tous les appels passent par **`PrediMaintClient`** (`src/predimaint/client.py`,
  httpx) : une seule classe gère l'URL, les clés technicien/admin, les délais
  et transforme toute erreur en `PrediMaintError` (code + détail).
- **`web/index.html`** : client statique (prédiction + assistant) qui appelle
  l'API avec `fetch` et `X-API-Key`, autorisé par le CORS restreint.
- **`predimaint-predict`** : commande locale (`predimaint.cli`) qui valide le
  relevé avec `SensorReading`, charge le bundle et affiche le score **sans
  lancer l'API**. Codes de sortie : 0 succès, 1 modèle introuvable, 2 relevé
  invalide.

### Étape 9 — Docker et CI/CD

- **`Dockerfile`** : image API (FastAPI + fiches embarquées, paquet installé
  pour exposer `predimaint-predict`, utilisateur non-root). Le modèle, `index/`
  et `logs/` sont montés par le compose.
- **`Dockerfile.ui`** : image UI (Streamlit + client `predimaint` installé avec
  `--no-deps`, httpx à la place de requests, **sans scikit-learn**).
- **`docker-compose.yml`** : API + UI sur le réseau interne, healthcheck,
  volumes `models/` (lecture seule), `index/` et `logs/` (écriture), Ollama
  hôte via `host.docker.internal`.
- **CI GitHub Actions (`projet-ci.yml`)** : à chaque push, ruff → pytest →
  `predimaint-predict --version` → construction du wheel → évaluation hit@3
  hors ligne → build Docker + fumée `/health` → test de charge p95 < 150 ms.
  Sur un **tag `v*`**, le job `publier-image` envoie les images API et UI vers
  `ghcr.io` (soumis aux droits sur le package).

---

## 6. Qui fait quoi : la carte des technologies

| Technologie | Son rôle dans PrediMaint | Où la trouver |
|---|---|---|
| **Python 3.11+** | Langage unique (API, modèle, RAG, UI, scripts) | tout le projet |
| **Pandas / NumPy** | Chargement AI4I, variables dérivées, statistiques | `data.py`, `features.py`, `train.py` |
| **scikit-learn** | Régression logistique (baseline), RandomForest, validation croisée, métriques | `train.py` |
| **joblib** | Un seul fichier bundle `models/model.joblib` | `train.py`, `predict.py` |
| **FastAPI + Pydantic** | API REST, validation stricte (`SensorReading`, `Incident`…), OpenAPI `/docs` | `api.py`, `schemas.py` |
| **uvicorn** | Serveur ASGI qui exécute l'API | `Dockerfile`, README |
| **httpx** | Client Python `PrediMaintClient` (UI et scripts) + appels Ollama | `client.py`, `llm.py`, `rag_index.py` |
| **Streamlit** | Interface technicien/admin en quatre onglets | `ui/app.py` |
| **HTML/JS (fetch)** | Client web statique avec `X-API-Key` et CORS | `web/index.html` |
| **TF-IDF (scikit-learn)** | Recherche documentaire hors ligne, socle et repli de l'assistant | `rag.py`, `corpus.py` |
| **Ollama — qwen3-embedding:0.6b** | Embeddings pour la recherche sémantique (150/30, préfixe `document > section`) | `rag_index.py` |
| **Ollama — qwen2.5:1.5b** | Rédaction sourcée des réponses et extraction d'incident en JSON | `rag.py`, `llm.py` |
| **Markdown + HTML commenté** | Six fiches de maintenance, dont `tarifs-pieces.md` réservée admin | `docs/fiches/` |
| **MLflow** | Traçabilité des runs : paramètres, métriques, baselines, modèle, `data_sha256` | `train.py`, `mlflow.db` (hors Git) |
| **DVC** | Pipeline reproductible `download` → `train`, `dvc.lock`, `params.yaml` | `dvc.yaml`, `dvc.lock` |
| **Docker + Compose** | Deux images reproductibles et un déploiement en deux services | `Dockerfile`, `Dockerfile.ui`, `docker-compose.yml` |
| **pytest** | 151 tests hors ligne (réseau, Ollama et CSV réels remplacés par des doubles) | `tests/` |
| **ruff** | Style et qualité (E, F, I, B, UP) | `pyproject.toml`, CI |
| **Git / GitHub / Actions** | Versionnement, CI, artefacts Docker, publication ghcr sur tag | `.github/workflows/projet-ci.yml` |
| **setuptools (`pyproject.toml`)** | Paquet installable, extras `ui`/`dev`, commande `predimaint-predict` | `pyproject.toml` |

---

## 7. Une journée dans l'atelier (scénario récapitulatif)

1. **06 h 00 — La machine tourne.** Le technicien entre les capteurs dans
   Streamlit. L'UI appelle `POST /predict` via `PrediMaintClient`. L'API valide,
   calcule les variables, interroge la forêt et renvoie « probabilité 0,72 —
   alerte haute — mode probable HDF ». Le relevé est écrit dans
   `logs/predictions.jsonl`.
2. **06 h 01 — Il veut la procédure.** L'UI pré-remplit l'assistant avec HDF.
   La question remonte au corpus ; le technicien voit la fiche HDF et sa
   procédure, avec ses sources. S'il avait demandé le prix d'une pièce, la
   fiche admin aurait été masquée et il aurait reçu `PAS_TROUVE`.
3. **06 h 03 — Il déclare l'incident.** Le message libre est transformé par le
   LLM local en incident structuré, validé par Pydantic, prêt à être consigné.
4. **06 h 05 — Le responsable supervise.** Sur l'onglet Supervision, il voit
   les compteurs, la version du modèle en service et la dérive : avec plus de
   30 relevés, il vérifie que les températures et couples reçus restent proches
   de ceux de l'entraînement.
5. **Le soir — Un développeur modifie le code.** Il pousse sur `main` ; la CI
   rejoue ruff, les 151 tests, le wheel, le hit@3, construit l'image et lance
   le test de charge. S'il pose un tag `v*`, les images partent vers ghcr.io.

---

## 8. Comment vérifier soi-même

```bash
cd Projet
ruff check src ui tests scripts
pytest -q                       # 151 tests, hors ligne, ~40 s

# rejouer la chaîne données -> modèle (nécessite réseau la 1re fois)
dvc repro
dvc metrics show

# sans API : prédiction locale
predimaint-predict M 298.1 308.6 1551 42.8 0

# API + interface
uvicorn predimaint.api:app --port 8000
streamlit run ui/app.py

# évaluation de la recherche documentaire hors ligne
python scripts/eval_rag.py --min-hit3 0.9
```

Mesures réelles de référence (17/12/2026) : hit@3 TF-IDF **1,00** (17/17),
hit@1 0,88 ; hit@3 sémantique **1,00**, hit@1 0,71 ; réponse LLM ~6 s ;
extraction d'incident ~8,7 s ; test de charge p95 **66,8 ms** pour 100 requêtes
(critère 150 ms).

---

## 9. Ce qui est assumé comme limite

- **Probabilités non calibrées** : le seuil 0,31 est un point de fonctionnement
  orienté rappel ; une calibration Platt/isotone est la prochaine étape pour
  afficher un vrai pourcentage de risque.
- **Sécurité par rôles, pas authentification complète** : deux clés
  d'environnement, pas de TLS, pas de comptes individuels, pas de rate limiting.
- **Pas de stockage DVC distant** ni de rejeu DVC en CI : le cache reste local.
- **Publication ghcr** : le job existe pour les tags `v*`, mais le push réel
  dépend des droits du compte sur le package.
- **TP8 « deux PC »** : non réalisé (un seul poste disponible) ; l'API accepte
  `PREDIMAINT_LLM_URL` pour pointer vers un poste distant.
- **Ollama reste optionnel** : sans lui, l'assistant est extractif (TF-IDF) et
  `/incident` répond 503 ; c'est un choix pour que le service ne dépende jamais
  d'une ressource externe.

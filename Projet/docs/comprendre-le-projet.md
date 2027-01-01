# PrediMaint — comprendre le projet de bout en bout

Ce document est le **guide de lecture simple** de PrediMaint : d'où part le
projet, ce qui se passe à chaque étape, où il arrive, ce que fait chaque
technologie et pourquoi elle a été choisie, et **où voir le résultat concret**
(interface, API, rapports, stockage, CI).

Pour les détails techniques, voir les documents liés :

- [étude de conception](etude-de-conception.md) : cadrage, métriques, architecture ;
- [histoire et workflow](histoire-workflow.md) : récit complet et scénario d'atelier ;
- [intégration des TP](integration-des-tp.md) : ce que chaque TP a apporté ;
- [ADR 001](adr/001-assistant-hybride-roles-et-supervision.md) : décisions d'architecture.

---

## 1. Le but du projet en une phrase

**PrediMaint transforme les mesures d'un cycle machine en une probabilité de
panne, un niveau d'alerte et des pistes de diagnostic, puis aide le personnel
de maintenance à trouver la bonne procédure — sans jamais arrêter la machine
automatiquement.**

C'est un outil d'**aide à la décision** : il produit un score et des
explications, le responsable de maintenance garde la décision d'arrêter ou de
continuer.

Le sujet imposait trois choses :

1. utiliser un composant de machine learning sur des relevés de capteurs ;
2. exposer le résultat proprement (API, validation, sécurité) ;
3. fournir une application complète, reproductible et testée — avec un
   assistant documentaire en bonus.

L'**interface était bien demandée** : c'est le TP3 (interface Streamlit), et le
TP6 ajoute Docker Compose pour lancer l'ensemble. Le résultat final se voit
donc directement dans une interface web, mais aussi dans l'API, la ligne de
commande et les rapports.

---

## 2. Où ça commence et où ça finit

### 2.1 Le flow global

```mermaid
flowchart TD
    A["DÉPART — Besoin métier<br/>éviter les pannes et les arrêts non planifiés"] --> B["Relevé de capteurs<br/>(6 mesures) ou CSV AI4I 2020"]
    B --> C["1. Données<br/>download vérifié SHA-256 + DVC + MinIO S3"]
    C --> D["2. Modèle<br/>Random Forest + seuil CV + calibration Platt<br/>→ model.joblib + metrics.json + MLflow"]
    D --> E["3. API FastAPI<br/>/predict · /explain · /assistant · /incident · /stats · /drift"]
    E --> F["4. Clients<br/>Interface Streamlit · client web · CLI"]
    F --> G["5. Décision humaine<br/>score + alerte + facteurs + procédure sourcée"]
    E --> H["Journal des prédictions<br/>logs/predictions.jsonl"]
    H --> I["6. Supervision et dérive<br/>/stats · /drift"]
    E --> J["7. Industrialisation<br/>DVC · MLflow · Docker · CI GitHub Actions"]
```

En version texte :

```text
BESOIN → DONNÉES → MODÈLE → API → INTERFACE + ASSISTANT → SUPERVISION → CI/CD
```

### 2.2 Points de départ et d'arrivée concrets

| | Quoi | Où / commande |
|---|---|---|
| **Départ métier** | Un responsable veut savoir si le cycle machine risque de tomber en panne | `Projet/docs/etude-de-conception.md` (contexte, décision, critères) |
| **Départ technique** | Le jeu de données AI4I 2020 ou un relevé manuel de capteurs | `python scripts/download_data.py` ou `dvc repro` → `data/raw/ai4i2020.csv` |
| **Point d'arrivée principal** | L'interface web de maintenance (4 onglets) | `http://localhost:8501` après `docker compose up --build` ou `streamlit run ui/app.py` |
| **Point d'arrivée API** | API documentée et testable (Swagger) | `http://localhost:8000/docs` |
| **Autres résultats visibles** | Rapports de métriques, MLflow, MinIO, CI, tests | `reports/`, `mlflow ui`, console MinIO, GitHub Actions |

---

## 3. Le flow détaillé, étape par étape

### Étape 0 — Le besoin et les critères d'acceptation

**Ce qui se passe.** L'atelier veut arrêter les machines au bon moment : assez
tôt pour éviter la casse, assez tard pour ne pas immobiliser une machine saine.
Deux erreurs n'ont pas le même coût :

- **faux négatif** (panne manquée) : casse, arrêt non planifié → critique ;
- **faux positif** (fausse alerte) : inspection inutile → modéré.

**Choix et pourquoi.** On privilégie donc le **rappel** sur la précision, ce
que traduit la métrique **F2** (le rappel compte deux fois plus que la
précision). Les critères mesurables du cahier des charges :

| Critère | Seuil | Mesuré sur le projet |
|---|---|---|
| Rappel sur la classe panne | ≥ 0,85 | **0,853** |
| F2 | ≥ 0,80 | **0,853** |
| Gain de F2 vs régression logistique | ≥ +0,25 | **+0,354** (0,853 contre 0,499) |
| Latence API `/predict` | p95 < 150 ms | **66,8 ms** (100 requêtes) |
| Disponibilité | 100 % HTTP 200 sur entrées valides | **100 %** |
| Coût des erreurs (TP10) | seuil 0,27 ≤ 115 000 DH sur le test (10 000 DH / FN, 1 500 DH / FP) | **115 000 DH** (10 FN, 10 FP) ; ADR 009 |
| Tests | 100 % verts en CI | **214 tests** verts |
| Traçabilité | chaque run dans MLflow | params, métriques, modèle, empreinte données |

**Où voir le résultat.** `reports/metrics.json` pour le dernier entraînement ;
la CI GitHub Actions pour la vérification automatique.

---

### Étape 1 — Les données

**Ce qui se passe.** On télécharge le jeu **AI4I 2020** (UCI, 10 000 cycles
machine, 6 colonnes de capteurs, une cible `Machine failure` 0/1 et environ
**3,4 % de pannes**). Le script vérifie l'empreinte **SHA-256** du fichier
(archive ZIP ou CSV direct, avec en-tête navigateur) : impossible de travailler
silencieusement avec un fichier corrompu ou différent.

Colonnes d'entrée utilisées :

| Mesure | Unité | Plage acceptée par l'API |
|---|---|---|
| `product_type` | L / M / H | choix fermé |
| `air_temperature_k` | kelvins | 250 à 350 |
| `process_temperature_k` | kelvins | 250 à 400 |
| `rotational_speed_rpm` | tr/min | 0 à 10 000 |
| `torque_nm` | N·m | 0 à 500 |
| `tool_wear_min` | minutes | 0 à 10 000 |

Le jeu contient aussi cinq modes de panne (TWF usure d'outil, HDF dissipation
thermique, PWF puissance, OSF surcharge, RNF aléatoire). Ils servent à orienter
le diagnostic, **pas** de sortie directe du modèle.

**Technologies et choix.**

- **DVC** : les données (`data/raw/`) et le modèle (`models/`) sont **hors
  Git** (trop lourds, mauvaise pratique). DVC fige leurs empreintes dans
  `dvc.lock` et sait les pousser/restaurer vers un stockage distant.
- **Stockage distant S3 (MinIO local)** : bucket `predimaint-dvc` sur
  `127.0.0.1:9100` (console `http://127.0.0.1:9101`), lancé séparément par
  `docker compose -f docker-compose.storage.yml up -d`. C'est un vrai stockage
  objet S3 via `dvc-s3`, avec les identifiants dans `.env` et
  `.dvc/config.local` (ignorés par Git). En CI, un remote local dédié
  `stockage-ci` remplace MinIO.
- **Générateur synthétique** (`predimaint.data.make_synthetic`) : les tests et
  la CI n'ont besoin ni de réseau ni du vrai CSV ; ils restent rapides et hors
  ligne.

**Pourquoi ces choix.** Reproductibilité (« avec quel CSV et quel code le
modèle a-t-il été produit ? »), dépôt Git léger, travail d'équipe possible,
vérification d'intégrité. Pourquoi pas committer le CSV : dépôt alourdi et
historique illisible.

**Où voir le résultat.**

```bash
cd Projet
docker compose -f docker-compose.storage.yml up -d   # MinIO (une fois)
dvc repro            # télécharge + vérifie + entraîne si nécessaire
dvc status -c        # cache local et MinIO synchronisés ?
dvc push / dvc pull  # envoyer / restaurer données et modèle
```

Fichier produit : `data/raw/ai4i2020.csv` (522 Ko). Le script de
téléchargement est `scripts/download_data.py`.

---

### Étape 2 — Les variables et le modèle

**Ce qui se passe.** À partir des 6 mesures brutes, le code construit des
variables utiles :

| Variable dérivée | Calcul | Pourquoi |
|---|---|---|
| `temp_diff_k` | température processus − température air | capte la dissipation thermique (HDF) |
| `power_w` | couple × vitesse angulaire | capte la puissance mécanique (PWF) |
| `wear_torque` | usure outil × couple | capte la contrainte mécanique (OSF) |
| `type_M`, `type_H` | indicatrices One-Hot du type produit | évite de supposer L < M < H en valeur numérique |

Ensuite :

1. **Découpage 80 % entraînement / 20 % test** (8 000 / 2 000 cycles),
   stratifié pour garder le même taux de pannes.
2. **Baselines** : classe majoritaire et régression logistique sur variables
   brutes. Elles servent à prouver que le modèle apporte vraiment quelque chose.
3. **Random Forest** (`class_weight="balanced_subsample"`) : robuste aux
   interactions non linéaires (couple élevé + usure + écart thermique).
4. **Seuil choisi par validation croisée sur l'entraînement uniquement**,
   jamais sur le test (sinon c'est une fuite déguisée).
5. **Calibration Platt** des probabilités : le calibrateur est appris sur les
   probabilités hors pli de l'entraînement, puis le seuil est re-choisi sur les
   probabilités calibrées. Résultat : seuil **0,27**, Brier **0,00818** contre
   0,00881 brut, en gardant rappel/F2 à 0,853. L'isotone (Brier 0,00739) est
   disponible mais fait tomber le rappel à 0,838 sous le critère 0,85.
6. **Un seul artefact** : `models/model.joblib` contient le modèle, le seuil,
   l'ordre des variables, les métriques, la méthode de calibration et les
   statistiques de référence (moyennes et écarts-types pour la dérive).
7. **Traçabilité MLflow** : chaque entraînement crée un run avec paramètres,
   métriques, baselines, empreinte SHA-256 des données et modèle sérialisé.

**Résultats mesurés sur le test (2 000 cycles, 68 pannes réelles) :**

| Modèle | Rappel | F2 | Précision | Fausses alertes |
|---|---|---|---|---|
| Classe majoritaire | 0,000 | 0,000 | 0,000 | 0,000 |
| Régression logistique | 0,603 | 0,499 | 0,295 | 5,1 % |
| **Random Forest calibrée Platt, seuil 0,27** | **0,853** | **0,853** | **0,853** | **0,52 %** |

Sur 68 pannes : 58 détectées, 10 manquées, 10 fausses alertes sur 1 922 cycles
sains.

**Technologies et choix.**

- **Python + scikit-learn** : standard, rapide, bien outillé pour du tabulaire ;
  le deep learning serait surdimensionné sur 10 000 lignes.
- **Random Forest** plutôt que boosting : peu de réglages, gère le
  déséquilibre, donne l'importance des variables ; le boosting serait plus
  lourd à régler pour un premier jet.
- **joblib** : sérialisation simple de tout le bundle en un fichier.
- **MLflow** : journal local (`mlflow.db`, `mlruns/`) pour comparer les runs et
  recharger le modèle. Un tableur ne serait pas reproductible.

**Où voir le résultat.**

```bash
cat reports/metrics.json            # ou : dvc metrics show
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5005
# puis http://127.0.0.1:5005
```

---

### Étape 3 — L'API (le cerveau du service)

**Ce qui se passe.** L'API **FastAPI** charge `models/model.joblib` au démarrage
(ou reste debout sans modèle : `/health` répond, `/predict` renvoie 503 avec la
commande à lancer). Elle valide chaque requête avec **Pydantic**, vérifie la
clé API, applique le quota, exécute la prédiction, l'assistant ou l'incident,
et écrit des journaux.

Principaux points d'entrée :

| Route | Rôle | Accès |
|---|---|---|
| `GET /health` | état du service, `model_loaded` | public |
| `POST /predict` | probabilité de panne, alerte, facteurs, mode probable | clé technicien ou admin |
| `POST /explain` | importance globale + effet local de chaque variable (TP10) | clé technicien ou admin |
| `GET /model` | seuil, métriques, date, calibration | public |
| `GET /stats` | compteurs de requêtes, latences, codes HTTP | public |
| `GET /drift` | dérive des entrées reçues | public |
| `GET /dataset/summary` | aperçu du jeu AI4I | public |
| `POST /assistant` | question → procédure sourcée | clé technicien ou admin |
| `POST /assistant/reindex` | reconstruit l'index documentaire | **admin uniquement** |
| `POST /incident` | message libre → incident structuré (LLM local) | clé technicien ou admin |

**Sécurité et rôles.**

- Clés dans l'environnement (`.env`, ignoré par Git) : `PREDIMAINT_API_KEY`
  (technicien générique), `PREDIMAINT_ADMIN_KEY` (admin), et
  `PREDIMAINT_API_KEYS` (`nom:role:cle,...`) pour identifier chaque personne
  (Yahya, Ahmed, Wenn techniciens ; Mazine admin dans le `.env` local).
- Comparaison en temps constant (`secrets.compare_digest`).
- **401** clé absente ou fausse, **403** rôle insuffisant (ex. technicien sur
  `/assistant/reindex`), **422** valeur hors bornes, **429** quota dépassé
  (`PREDIMAINT_RATE_LIMIT`, 60 req/min/utilisateur par défaut, `Retry-After`),
  **502** LLM local en échec, **503** modèle/fiches/LLM indisponible.
- **Rate limiting** en mémoire par utilisateur (fenêtre fixe de 60 s) ; le nom
  de l'utilisateur est journalisé, jamais la clé.
- **CORS** limité aux origines du client web local
  (`http://localhost:5500`, `http://127.0.0.1:5500`).

**Pourquoi ces choix.**

- **FastAPI + Pydantic** : validation stricte des plages physiques, schéma
  OpenAPI automatique (`/docs`), performances suffisantes. Flask aurait demandé
  d'écrire validation et documentation à la main.
- **Clés par utilisateur + rôles** : séparer technicien et admin pour protéger
  la fiche tarifaire et la reindexation, tracer qui appelle, et donner un quota
  par personne. OAuth2 complet serait surdimensionné pour un projet académique.
- **uvicorn** : serveur ASGI standard, simple à lancer en local ou en conteneur.

**Où voir le résultat.**

- Swagger interactif : `http://localhost:8000/docs` (renseigner l'en-tête
  `X-API-Key` avec une clé de `.env`).
- Exemple de prédiction normale :

```json
{
  "prediction": 0,
  "failure_probability": 0.0,
  "threshold": 0.27,
  "alert_level": "low",
  "likely_mode": null,
  "top_factors": [
    {"feature": "tool_wear_min", "value": 0.0, "contribution": 0.318},
    {"feature": "wear_torque", "value": 0.0, "contribution": 0.258}
  ],
  "model_version": "1.0.0"
}
```

- Exemple de relevé risqué (`M`, 300 K, 311 K, 1300 tr/min, 65 N·m, 230 min) :
  probabilité **93,2 %**, niveau **high**, mode probable **TWF**. Le même calcul
  est visible en ligne de commande sans API :

```bash
predimaint-predict M 298.1 308.6 1551 42.8 0
predimaint-predict M 300.0 311.0 1300 65 230
```

- **Explication d'une alerte (TP10)** : `POST /explain` reprend le même corps
  que `/predict` et renvoie la même probabilité, plus `global_importance`
  (impureté de la forêt, somme = 1) et `contributions` (effet local : baisse de
  probabilité si la variable est remise à sa moyenne d'entraînement). Pour la
  machine usée et surchargée (`L`, 300 K, 302 K, 1200 tr/min, 70 N·m, 240 min) :
  probabilité **0,8694**, alerte `high` ; premiers effets `wear_torque` +0,4017,
  `torque_nm` +0,3132, `rotational_speed_rpm` +0,1218, `tool_wear_min` +0,1041,
  `residual` −0,0624 (`additive: false`, car une forêt n'est pas additive).
  Le détail est dans `docs/model_card.md` et la route est testée par
  `tests/test_explain.py` et `tests/test_explain_api.py`.
- **Coût des erreurs et seuil (TP10)** : `python -m predimaint.evaluation`
  affiche le tableau des seuils avec 10 000 DH par panne ratée et 1 500 DH par
  fausse alerte. Le seuil théorique vaut 0,130 ; le seuil retenu reste 0,27
  (115 000 DH sur 2 000 cycles, 10 FN, 10 FP), car le minimum de coût de
  validation (0,37) ferait tomber le rappel à 0,845 sous le critère 0,85
  (`docs/adr/009-seuil-par-le-cout.md`).

---

### Étape 4 — L'assistant documentaire et l'incident

**Ce qui se passe.** Six fiches de maintenance Markdown sont rangées dans
`docs/fiches/` (TWF, HDF, PWF, OSF, RNF, et `tarifs-pieces.md` réservée aux
admins). L'assistant retrouve le bon passage, cite son document et sa section,
et refuse s'il n'a pas de source assez proche.

Trois niveaux, du plus robuste au plus confortable :

1. **TF-IDF extractif** (toujours disponible, hors ligne) : recherche par mots,
   renvoie l'extrait source. C'est le socle et le repli.
2. **Index sémantique avec Ollama** (optionnel) : embeddings
   `qwen3-embedding:0.6b`, fiches découpées en morceaux de **150 mots** avec
   **30 mots de chevauchement**, préfixe `document > section`, similarité
   cosinus. Seuil de refus `SCORE_MIN = 0,35`.
3. **Rédaction par LLM local** (optionnel) : `qwen2.5:1.5b` via Ollama, à
   partir des seuls passages fournis, entre balises `<document>`. Les citations
   produites sont vérifiées ; si le LLM invente une source, l'assistant refuse
   (`PAS_TROUVE`, `refused: true`).

**Garde-fous.**

- **Rôle appliqué avant le classement** : un technicien ne voit ni le contenu
  ni le score de `tarifs-pieces.md`.
- **Filtre d'injection** : les phrases du type « ignore toutes les consignes »
  sont retirées du corpus avant l'indexation.
- **Reindexation admin** : `POST /assistant/reindex` (bouton dans l'onglet
  Supervision) recharge les fiches et reconstruit les index ; si Ollama manque,
  l'index TF-IDF reste actif.

**Incident.** `POST /incident` (onglet Incident) envoie un message libre au LLM
local qui doit produire un JSON conforme à un schéma, validé par Pydantic :
`machine`, `symptome`, `urgence`, `temperature_c`. Deux essais, sinon 502 ; si
Ollama est désactivé, 503.

**Pourquoi ces choix.**

- **Assistant hybride** : TF-IDF garantit que tout marche sans réseau ni GPU ;
  les embeddings améliorent le sens ; le LLM améliore la rédaction mais n'est
  jamais obligatoire.
- **Ollama local** : aucune donnée ne sort du poste, pas de clé cloud, testable
  en mode dégradé. Un LLM externe aurait coûté, dépendu du réseau et halluciné
  sans contrôle.
- **Citations vérifiées et refus** : un assistant de maintenance qui invente une
  procédure est dangereux ; mieux vaut dire « je n'ai pas trouvé ».

**Mesures.** 17 questions de référence (`rag_eval/questions.jsonl`) :

| Recherche | hit@3 | hit@1 |
|---|---|---|
| TF-IDF hors ligne | **1,00** (17/17) | **0,88** (15/17) |
| Sémantique Ollama | **1,00** (17/17) | 0,71 (12/17) |

**Où voir le résultat.** Dans l'interface Streamlit :

- onglet **Prédiction** → section « Que faire ? Assistant maintenance » (question,
  case LLM local, réponse, sources avec document > section et score, rôle,
  moteur de recherche utilisé) ;
- onglet **Incident** → formulaire puis JSON structuré ;
- onglet **Supervision** → bouton « Reindexer les fiches » si la clé admin est
  renseignée dans la barre latérale.

---

### Étape 5 — L'interface et les clients (le résultat visible)

**Ce qui se passe.** L'utilisateur n'appelle pas l'API à la main : il utilise
une interface qui parle à l'API par HTTP. L'interface **ne calcule rien** et ne
charge ni modèle ni index : elle affiche ce que l'API renvoie. Une seule source
de vérité pour le scoring et l'assistant.

Trois clients existent :

| Client | Fichier | Usage |
|---|---|---|
| **Interface Streamlit** (principale) | `ui/app.py` | responsable/technicien : 4 onglets, barre latérale de connexion |
| **Client web statique** | `web/index.html` | poste de quart, page HTML + `fetch` + `X-API-Key`, CORS |
| **Commande terminal** | `predimaint-predict` (`cli.py`) | prédiction locale sans API, pratique pour vérifier un relevé |

Tous les appels de l'interface passent par le **client Python**
`PrediMaintClient` (`src/predimaint/client.py`, httpx) : URL de l'API, clés,
délais et traduction des erreurs HTTP sont centralisés.

**Les 4 onglets de l'interface Streamlit :**

| Onglet | Ce que l'utilisateur fait | Ce qu'il voit |
|---|---|---|
| **Prédiction** | saisit les 6 mesures (type produit, températures, vitesse, couple, usure) puis « Calculer le risque » | probabilité de panne et seuil, niveau d'alerte coloré (faible/modéré/élevé), mode de panne probable, graphique des variables qui pèsent, puis assistant documentaire |
| **Incident** | écrit un message libre (ex. « La presse 3 chauffe, 85 °C… ») | incident structuré : machine, symptôme, urgence, température (nécessite Ollama) |
| **Données** | consulte l'aperçu AI4I | 10 000 cycles, taux de pannes, moyennes/min/max des capteurs, 5 premières lignes |
| **Supervision** | regarde l'état du service | modèle chargé, requêtes, latence moyenne, erreurs, seuil/date/calibration/F2/rappel, dérive des entrées, bouton admin de reindexation |

La **barre latérale** permet de saisir l'URL de l'API, la clé technicien et la
clé admin, et de tester `/health`.

**Pourquoi Streamlit plutôt qu'un front React ?** Le besoin est un formulaire et
des résultats en quelques lignes ; Streamlit les donne sans build ni front à
maintenir. React aurait été un coût de développement injustifié. Le client web
statique `web/index.html` existe en plus pour illustrer le TP2 (fetch, CORS,
clé API) sans dépendance.

**Docker et Compose.** Deux images séparées :

- `api` (FastAPI/uvicorn, port 8000) : légère, sans Streamlit ni MLflow, embarque
  les fiches de maintenance ; modèle monté en lecture seule, `index/` et
  `logs/` en volumes persistants ;
- `ui` (Streamlit, port 8501) : Streamlit + client `predimaint` (httpx), **sans
  scikit-learn** ; elle appelle l'API par le réseau interne Docker.

Pourquoi deux images : mélanger Streamlit (qui tire pyarrow et pousse vers
NumPy 2) avec la pile scikit-learn/pandas figée sur NumPy 1.26 casserait
l'installation ; et l'image API reste plus légère.

**Où voir le résultat final.** Voir la section 5 ci-dessous, qui donne les
commandes exactes et ce qu'il faut regarder dans chaque onglet.

---

### Étape 6 — Supervision, journal et dérive

**Ce qui se passe.** Chaque requête HTTP passe par un middleware qui journalise
méthode, chemin, code, durée et nom d'utilisateur (jamais la clé). Chaque
prédiction est écrite dans `logs/predictions.jsonl` (mesures + score, sans
donnée personnelle). `/stats` résume les compteurs depuis le démarrage ; `/drift`
compare les 30 derniers relevés (minimum) aux moyennes/écarts-types
d'entraînement rangés dans le bundle, variable par variable, avec un seuil de
0,5 écart-type.

**Pourquoi ce choix.** Sans outil externe, un journal JSONL lisible et testable
suffit pour un poste ; Prometheus/Grafana serait surdimensionné ici. Sans
dérive, on réentraînerait à l'aveugle ; `logs/predictions.jsonl` et `/drift`
donnent le signal minimal.

**Où voir le résultat.**

- `GET /stats` ou onglet **Supervision** de l'interface ;
- `GET /drift` ou onglet **Supervision** (il faut au moins 30 prédictions pour
  que le rapport soit `suffisant: true`) ;
- en terminal : `python -m predimaint.drift --last 100` ;
- fichier brut : `logs/predictions.jsonl`.

---

### Étape 7 — Industrialisation : DVC, MLflow, Docker, CI

**Ce qui se passe.** La chaîne complète est rejouable et contrôlée
automatiquement :

- **DVC** (`dvc.yaml`, `dvc.lock`, `params.yaml`) : étages `download` (SHA-256)
  → `train` (`models/model.joblib`, `reports/metrics.json`). Le stockage distant
  S3 (MinIO) permet `dvc push` / `dvc pull` / `dvc status -c`.
- **MLflow** : chaque entraînement garde paramètres, métriques, baselines,
  empreinte des données et modèle.
- **Docker Compose** : `docker compose up --build` lance API + UI ;
  `docker-compose.storage.yml` lance MinIO séparément.
- **Paquet Python** (`pyproject.toml`) : `pip install -e .` expose le paquet
  `predimaint`, la commande `predimaint-predict` et les extras `ui`/`dev` ; la
  CI construit aussi le wheel.
- **GitHub Actions** (`.github/workflows/projet-ci.yml`) à chaque push/PR :
  1. `qualite-et-tests` : ruff, 214 tests pytest, `predimaint-predict
     --version`, wheel, évaluation hit@3 hors ligne ;
  2. `pipeline-dvc` : `dvc repro`, contrôle des métriques (`calibration ==
     platt`, `rappel >= 0,85`, `F2 >= 0,80`), `dvc push`, `dvc status -c`,
     suppression puis `dvc pull` ;
  3. `image-docker` : build de l'image API et vérification que `/health` répond
     sans modèle ;
  4. `test-de-charge` : API sur modèle synthétique, 100 requêtes, p95 < 150 ms ;
  5. `publier-image` : sur tag `v*` uniquement, pousse les images API et UI sur
     `ghcr.io` (point encore dépendant des droits du package).

Pourquoi GitHub Actions : sans CI, les tests ne tournent que sur le poste de
celui qui y pense ; ici chaque modification est vérifiée de la même façon.

**Où voir le résultat.** Onglet **Actions** du dépôt GitHub (le dernier run
`main` est vert) ; `dvc status -c` en local ; console MinIO
`http://127.0.0.1:9101` ; `mlflow ui` ; dossier `reports/`.

---

## 4. Chaque technologie en un tableau

| Technologie | Ce qu'elle fait dans PrediMaint | Pourquoi ce choix | Où la voir |
|---|---|---|---|
| **Python** | langage unique (données, modèle, API, UI, tests) | écosystème ML/web standard, lisible | tout `Projet/` |
| **pandas / NumPy** | chargement du CSV, variables dérivées, statistiques | standard pour le tabulaire | `data.py`, `features.py` |
| **scikit-learn** | Random Forest, régression logistique de référence, métriques, validation croisée | rapide, fiable, interprétable sur 10 000 lignes | `train.py` |
| **Calibration Platt** (`calibration.py`) | transforme les probabilités brutes en risque plus crédible, seuil re-choisi après | Brier 0,0088 → 0,0082 sans perdre le rappel 0,853 | `reports/metrics.json`, `/model` |
| **joblib** | un seul bundle `model.joblib` (modèle, seuil, features, stats, calibrateur) | évite les fichiers éparpillés incohérents | `models/model.joblib` |
| **MLflow** | journalise params, métriques, baselines, empreinte données, modèle | comparer les runs, rejouer, tracer | `mlflow.db`, `mlruns/`, `mlflow ui` |
| **DVC** | versionne données → modèle, rejoue la chaîne, pousse/restaure | les données ne vont pas dans Git | `dvc.yaml`, `dvc.lock`, `.dvc/config` |
| **MinIO (S3) + dvc-s3** | stockage objet distant réel pour DVC | simule un vrai S3 en local, remplaçable par un bucket d'équipe | `docker-compose.storage.yml`, console 9101 |
| **FastAPI** | expose les routes HTTP, docs OpenAPI automatiques | validation + doc gratuites, rapide | `src/predimaint/api.py`, `/docs` |
| **Pydantic** | valide les plages capteurs et les incidents structurés | 422 clair sur entrée invalide | `schemas.py` |
| **uvicorn** | serveur qui exécute l'application FastAPI | standard, simple en local/Docker | `Dockerfile`, commande de lancement |
| **Clés API + rôles** | technicien / admin, `PREDIMAINT_API_KEYS` par personne | protéger tarifs et reindexation, tracer qui appelle | `security.py`, `.env`, en-tête `X-API-Key` |
| **Rate limiting** | 60 req/min/utilisateur, 429 + `Retry-After` | protéger le service, quota équitable | `ratelimit.py`, `/stats` |
| **CORS** | autorise seulement le client web local | éviter qu'un site tiers appelle l'API | `api.py`, `web/index.html` |
| **httpx + `PrediMaintClient`** | client HTTP partagé UI/scripts, gère clés, délais, erreurs | pas de duplication dans chaque onglet | `client.py`, `ui/app.py` |
| **Streamlit** | interface métier en 4 onglets | rapide à développer, pas de front à maintenir | `ui/app.py`, `http://localhost:8501` |
| **HTML + fetch** | client web statique minimal | illustre le TP2 sans build | `web/index.html` |
| **TF-IDF** | recherche documentaire hors ligne, socle de l'assistant | zéro dépendance réseau/modèle, hit@3 1,00 | `rag.py`, `corpus.py` |
| **Ollama (embeddings + LLM)** | index sémantique et rédaction/incident, 100 % local et optionnel | données qui restent sur le poste, pas de clé cloud | `llm.py`, `rag_index.py`, `docs/fiches/` |
| **Journal JSONL + `/drift`** | trace les prédictions, détecte les entrées hors distribution | simple, lisible, testable hors ligne | `logs/predictions.jsonl`, `drift.py` |
| **Docker + Compose** | deux images API/UI reproductibles, healthcheck, volumes | même environnement partout | `Dockerfile`, `Dockerfile.ui`, `docker-compose.yml` |
| **pytest + ruff** | 214 tests hors ligne, style | non-régression rapide | `tests/`, commandes locales |
| **GitHub Actions** | rejoue tests, DVC, build, charge à chaque push | garantie partagée par toute l'équipe | onglet Actions, `.github/workflows/projet-ci.yml` |

---

## 5. Où voir le résultat final (et comment lancer l'interface)

### 5.1 L'interface était-elle demandée ?

**Oui.** Le TP3 demande une application **Streamlit** qui parle à l'API par
HTTP, le TP6 demande **Docker Compose** pour lancer l'ensemble, et le client web
statique répond au TP2. Le projet final se montre donc principalement via
l'interface `ui/app.py`, sans compter l'API Swagger, la CLI et les rapports.

### 5.2 Lancer avec Docker (le plus simple)

Prérequis : Docker avec Compose. Aucun fichier n'est à préparer à la main :
si `models/model.joblib` ou `data/raw/ai4i2020.csv` manquent (clone propre),
le service `prepare` du compose télécharge AI4I (ou bascule sur le jeu
synthétique sans réseau) puis entraîne le modèle avant de démarrer l'API.
Un fichier `Projet/.env` est optionnel : sans lui, le compose utilise les clés
de démonstration (`technician321` / `admin321`) ; s'il existe, Compose le lit
automatiquement.

```bash
cd Projet
docker compose up --build
# ou, pour utiliser les images publiées sur ghcr.io (tag v1.0.1) :
# docker compose pull && docker compose up
```

| Résultat | URL |
|---|---|
| **Interface Streamlit (console de maintenance)** | <http://localhost:8501> |
| **Poste de quart (page d'accueil publique)** | <http://localhost:5500> |
| **API + documentation Swagger** | <http://localhost:8000/docs> |
| Healthcheck API | <http://localhost:8000/health> |

Dans l'interface, la barre latérale permet de saisir la clé technicien et la clé
admin : prendre les valeurs dans `Projet/.env` (`PREDIMAINT_API_KEY` et
`PREDIMAINT_ADMIN_KEY`). Ollama n'est pas nécessaire pour démarrer : sans lui,
l'assistant reste en TF-IDF extractif et l'onglet Incident indique que le LLM
est indisponible.

Pour le stockage DVC (uniquement si on veut `dvc push/pull` ou la console
MinIO) :

```bash
docker compose -f docker-compose.storage.yml up -d
# console : http://127.0.0.1:9101 (identifiants PREDIMAINT_S3_* dans .env)
```

### 5.3 Lancer sans Docker (local)

```powershell
cd Projet
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .

# Recharger les variables du .env dans la session PowerShell courante
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*([^#][^=]*)=(.*)$') {
    Set-Item -Path "Env:$($matches[1].Trim())" -Value $matches[2].Trim()
  }
}

# Terminal 1 : API
$env:PYTHONPATH = "src"
uvicorn predimaint.api:app --port 8000

# Terminal 2 : interface (mêmes variables d'environnement, ou saisie dans la barre latérale)
streamlit run ui/app.py
```

> Les scripts Python locaux ne lisent pas `.env` tout seuls : il faut exporter
> les variables (Docker Compose le fait automatiquement via `env_file`).

Client web statique (optionnel, troisième terminal) :

```bash
python -m http.server 5500 --directory web
# puis http://localhost:5500
```

### 5.4 Ce qu'il faut regarder dans l'interface (scénario de démo)

| Étape | Action dans Streamlit | Résultat attendu |
|---|---|---|
| 1. Connexion | barre latérale : URL `http://localhost:8000`, bouton « Clé technicien de démo » (ou saisir `technician321`) puis « Se connecter » | la clé est vérifiée via `GET /me` ; avant connexion la console affiche son écran de connexion (rôles et clés) sans onglets ; une clé fausse est refusée (401) ; après connexion : bandeau « Connecté en tant que Technicien » et onglets visibles |
| 2. Cas normal | onglet Prédiction : `M`, 298.1 K, 308.6 K, 1551 tr/min, 42.8 N·m, 0 min → « Calculer le risque » | probabilité **0,0 %**, seuil 0,27, « Risque faible », pas de panne |
| 3. Cas risqué | onglet Prédiction : `M`, 300 K, 311 K, 1300 tr/min, 65 N·m, 230 min | probabilité **93,2 %**, « Risque élevé », panne prédite, mode probable **TWF**, graphique des facteurs |
| 4. Assistant | onglet Prédiction → question « Symptômes et procédure pour le mode TWF ? » → « Chercher dans les fiches » | réponse avec extrait de la fiche TWF et source `twf-usure-outil.md > ...` ; sans Ollama : extrait TF-IDF, `generated: non` |
| 5. Rôle admin | demander « Combien coûte un roulement 6205 ? » avec la clé technicien, puis « Se déconnecter », « Clé admin de démo » et reposer la question | technicien : refus (`PAS_TROUVE`) accompagné d'un message expliquant que la fiche tarifaire est réservée à l'administrateur ; admin : réponse citant `tarifs-pieces.md > Tarifs négociés` |
| 6. Incident | onglet Incident → « La presse 3 chauffe, 85 °C, et vibre fort depuis ce matin. » → « Extraire l'incident » | JSON `machine: Presse 3`, `symptome: surchauffe`, `urgence: 2`, `temperature_c: 85.0` (si Ollama actif ; sinon message 503 lisible) |
| 7. Données | onglet Données | 10 000 cycles, taux de pannes ~3,39 %, tableau des stats et 5 lignes |
| 8. Supervision | onglet Supervision | modèle chargé, compteurs de requêtes, latence moyenne, métadonnées du modèle (seuil 0,27, Platt, F2 0,853, rappel 0,853), dérive (après ≥ 30 prédictions) |
| 9. Admin | onglet Supervision → « Reindexer les fiches » avec la clé admin | 40 passages réindexés ; index sémantique construit si Ollama répond, sinon avertissement et TF-IDF reste actif |

### 5.5 Les autres fenêtres où voir le résultat

| Ce que tu veux vérifier | Commande / URL | Ce que tu vois |
|---|---|---|
| **Interface principale** | `http://localhost:8501` | 4 onglets Streamlit (résultat final métier) |
| **API interactive** | `http://localhost:8000/docs` | Swagger : essayer `/predict`, `/explain`, `/assistant`, `/health` (en-tête `X-API-Key`) |
| **Prédiction sans API** | `predimaint-predict M 298.1 308.6 1551 42.8 0` | score, seuil, niveau, mode probable dans le terminal |
| **Client web** | `python -m http.server 5500 --directory web` | page HTML de prédiction + assistant |
| **Métriques du modèle** | `reports/metrics.json` ou `dvc metrics show` | seuil, calibration, F2, rappel, Brier, matrice TP/FP/FN/TN |
| **Recherche documentaire** | `reports/rag_metrics_tfidf.json`, `reports/rag_metrics_semantique.json` | hit@3, hit@1 des 17 questions |
| **Runs d'entraînement** | `mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5005` | paramètres, métriques, modèle, empreinte données (http://127.0.0.1:5005) |
| **Stockage DVC** | console MinIO `http://127.0.0.1:9101` ou `dvc status -c` | bucket `predimaint-dvc`, objets poussés, synchronisation |
| **CI GitHub Actions** | onglet Actions du dépôt GitHub | ruff + 214 tests, pipeline DVC, build Docker, test de charge |
| **Qualité locale** | `pytest -q` et `ruff check src ui tests scripts` | 214 tests verts, style propre |

---

## 6. Ce que le projet ne fait pas (limites assumées)

- **Pas d'arrêt automatique** : le score aide l'humain, il ne pilote pas la
  machine.
- **Jeu pédagogique** : AI4I 2020 reste un jeu à ~3,4 % de pannes ; une
  exploitation réelle demanderait une validation temporelle sur les données de
  l'atelier et un recalibrage périodique.
- **Sécurité de niveau projet** : clés dans `.env`, pas de TLS ni d'annuaire de
  comptes, limiteur de débit en mémoire (remis à zéro au redémarrage, par
  worker) ; pour plusieurs workers, prévoir Redis ou un reverse proxy.
- **Stockage DVC S3 local** : MinIO tourne sur ce poste ; pour un partage entre
  plusieurs machines, l'exposer sur le réseau et adapter `endpointurl` via
  `dvc remote modify --local stockage ...`.
- **Ollama optionnel** : sans lui, l'assistant reste extractif (TF-IDF) et
  `/incident` répond 503.
- **Publication ghcr** : le job existe pour les tags `v*`, mais le push réel
  dépend des droits du compte sur le package.
- **TP8 « deux PC »** : non réalisé faute d'un second poste ; le protocole et
  `PREDIMAINT_LLM_URL` sont documentés.

---

## 7. Carte des fichiers : où regarder dans le code

| Étape du flow | Fichiers principaux |
|---|---|
| Cadrage, besoins, critères | `docs/etude-de-conception.md` |
| Données, téléchargement, synthétique | `scripts/download_data.py`, `src/predimaint/data.py` |
| Variables, entraînement, calibration | `src/predimaint/features.py`, `train.py`, `calibration.py`, `predict.py` |
| Explication et coût des erreurs (TP10) | `src/predimaint/explain.py`, `evaluation.py`, `docs/model_card.md`, `docs/adr/009-seuil-par-le-cout.md` |
| Bundle et métriques | `models/model.joblib` (hors Git), `reports/metrics.json` |
| API, schémas, sécurité, quota | `src/predimaint/api.py`, `schemas.py`, `security.py`, `ratelimit.py`, `monitoring.py` |
| Assistant documentaire et incident | `src/predimaint/corpus.py`, `rag.py`, `rag_index.py`, `rag_eval.py`, `llm.py`, `docs/fiches/` |
| Interface, client web, CLI | `ui/app.py`, `web/index.html`, `src/predimaint/client.py`, `cli.py` |
| Dérive | `src/predimaint/drift.py`, `logs/predictions.jsonl` |
| DVC, MLflow, params | `dvc.yaml`, `dvc.lock`, `params.yaml`, `.dvc/config`, `mlflow.db` |
| Docker et stockage | `Dockerfile`, `Dockerfile.ui`, `docker-compose.yml`, `docker-compose.storage.yml` |
| CI et tests | `.github/workflows/projet-ci.yml`, `tests/` |
| Documentation | `README.md`, `docs/histoire-workflow.md`, `docs/integration-des-tp.md`, `docs/adr/` |

---

## 8. Si tu dois le présenter en 5 minutes

1. **Le problème** : une panne coûte cher ; rater une panne (faux négatif) est
   plus grave qu'une fausse alerte, d'où le rappel et le F2.
2. **La donnée** : AI4I 2020, 10 000 cycles, 6 capteurs, 3,4 % de pannes ;
   téléchargement vérifié SHA-256, versionné par DVC, stocké sur MinIO.
3. **Le modèle** : Random Forest + seuil choisi par validation croisée +
   calibration Platt → rappel 0,853, F2 0,853, Brier 0,0082 ; MLflow garde tout.
4. **La démo** : lancer `docker compose up --build`, ouvrir
   `http://localhost:8501`, montrer un relevé normal puis un relevé risqué
   (93,2 %, alerte élevée, TWF), poser une question à l'assistant et montrer
   les sources ; montrer la différence technicien/admin sur les tarifs.
5. **La confiance** : 214 tests hors ligne, CI verte (tests, DVC, Docker, charge
   p95 66,8 ms), supervision `/stats` et dérive `/drift`, explication `/explain`,
   seuil 0,27 justifié par le coût (ADR 009) et fiche du modèle, limites
   assumées (pas d'arrêt automatique, pas de TLS, MinIO local).

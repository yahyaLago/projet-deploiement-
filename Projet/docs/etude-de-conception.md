# Étude de conception — Prédiction de panne de machines

**Sujet n° 1** — Composant ML obligatoire + assistant RAG (optionnel)
**Groupe :** Mazine CHATER, Yahya BAID, Wenn BOUKA, Ahmed RAOUI
**Version :** 2.0 — version finale (projet livré le 16/12/2026)
**Date :** 16/12/2026

> Ce document suit la trame imposée : sections 1 à 5 (cahier de cadrage),
> puis sections 6 à 9 (architecture, choix technologiques, risques, limites).
> Les sections 1 à 5 sont volontairement courtes et vérifiables ; les
> sections 6 à 9 sont la préparation de la version finale.

---

## 0. Résumé

Un atelier industriel veut arrêter ses machines **au bon moment** : assez tôt
pour éviter la casse, assez tard pour ne pas immobiliser une machine saine.
Le système reçoit les relevés de capteurs (températures, vitesse, couple,
usure d'outil) et renvoie une **probabilité de panne** sur le cycle courant,
un **niveau d'alerte** et les **variables qui pèsent** dans la décision.
Le responsable de maintenance garde la main : le système aide à décider, il
ne déclenche aucun arrêt automatique.

Le projet est découpé en trois briques, toutes livrées : des **règles de
seuils** pour les dépassements critiques (elles orientent aussi le mode de
panne probable), un **modèle supervisé** (Random Forest) pour la panne
imminente, et un **assistant documentaire** qui retrouve la procédure
d'intervention dans cinq fiches de maintenance et **cite sa source**. Pour
rester hors ligne et sans hallucination possible, cet assistant fait de la
recherche TF-IDF extractive (pas de modèle de langage génératif) : la réponse
est un extrait de fiche, pas un texte inventé.

---

## 1. Contexte et utilisateurs

**Organisation.** Atelier de production industrielle avec un parc de machines
tournantes (fraises, tours CNC, moteurs) équipées de capteurs télémétriques.
Les relevés arrivent en continu : température d'air, température de processus,
vitesse de rotation, couple, usure d'outil.

**Utilisateur principal.** Le **responsable de maintenance préventive**. Il
planifie les interventions, arbitre l'arrêt ou le maintien en production, et
répond de la disponibilité de la ligne.

**Utilisateur secondaire.** Le **technicien de maintenance de quart**, qui
exécute l'inspection et a besoin de la procédure et du motif de l'alerte.

**Ce que l'utilisateur fait aujourd'hui.** Il surveille des seuils fixes par
capteur et intervient après une alerte ou une panne. Deux angles morts :
les combinaisons de variables qui se dégradent ensemble sans franchir aucun
seuil, et les arrêts décidés « au feeling » faute d'historique exploitable.

---

## 2. Problème et décision

**Décision prise avec le système.** Programmer un arrêt préventif (immédiat
ou au prochain créneau planifié) pour inspecter/remplacer un composant, ou
laisser la machine poursuivre son cycle.

**Fréquence.** À chaque lot de mesures (horaire ou par cycle), avec une revue
de synthèse à chaque prise de poste (toutes les 8 heures).

**Coût des erreurs.**

| Erreur | Conséquence | Gravité |
|---|---|---|
| Faux négatif (panne manquée) | Casse mécanique, arrêt non planifié, perte de matière, retard client, risque opérateur | **Critique** |
| Faux positif (fausse alerte) | Technicien mobilisé, arrêt prématuré, capacité perdue sur un créneau | Modéré |

**Conséquence de conception.** Le rappel (détecter les pannes) prime sur la
précision (ne pas alerter à tort). C'est ce que traduit la métrique F2, qui
pondère le rappel deux fois plus que la précision.

**Phrase de synthèse (utilisateur + décision).**

> « À chaque relève télémétrique ou prise de poste, le responsable de
> maintenance préventive utilise le score de risque de défaillance du système
> pour décider d'immobiliser préventivement une machine pour inspection ou de
> la maintenir en production. »

**Indicateur métier visé.** Réduire les arrêts non planifiés sans multiplier
les inspections inutiles : on suit le rappel (pannes détectées), le taux de
fausses alertes et le nombre d'arrêts évités.

---

## 3. Approche par sous-problème

Le problème est découpé pour appliquer l'échelle de décision : l'approche la
plus simple qui résout le besoin.

| Sous-problème | Approche retenue | Pourquoi le plus simple ne suffit pas |
|---|---|---|
| 1. Dépassement de seuils critiques immédiats | **Règles déterministes** (seuils constructeur) | Une règle fixe suffit : si la température dépasse le maximum de sécurité, on alerte sans modèle. Ces règles restent prioritaires sur le ML. |
| 2. Panne imminente (classification binaire) | **ML supervisé tabulaire** (Random Forest, comparé à une régression logistique) | Les pannes viennent d'interactions non linéaires (couple élevé + usure + écart thermique). Des seuils indépendants ratent ces combinaisons. |
| 3. Diagnostic et procédure (optionnel) | **RAG** sur les manuels de maintenance | Une recherche par mots-clés ne relie pas le mode de panne prédit, les symptômes mesurés et la procédure sourcée. |

**Ordre d'exécution dans le service.** Les règles de sécurité d'abord : si un
seuil critique est franchi, l'alerte est immédiate et le modèle ne peut pas la
« diluer ». Le modèle intervient ensuite pour le risque diffus.

**Ce qu'on ne fait pas.** Pas de RAG génératif avec un modèle de langage
(appel externe, risque d'hallucination) : l'assistant reste extractif et cite
ses sources. Pas de prédiction de durée de vie restante (RUL), pas de pilotage
direct de l'automate.

---

## 4. Données

### 4.1 Jeu de données

**AI4I 2020 Predictive Maintenance Dataset** — UCI Machine Learning Repository,
licence **CC BY 4.0** (usage académique autorisé). 10 000 observations
(cycles machine), 14 colonnes.

| Colonne | Type | Rôle |
|---|---|---|
| `UDI`, `Product ID` | identifiants | jamais utilisés comme variables |
| `Type` | L / M / H | qualité produit, encodée |
| `Air temperature [K]` | continue | capteur |
| `Process temperature [K]` | continue | capteur |
| `Rotational speed [rpm]` | continue | capteur |
| `Torque [Nm]` | continue | capteur |
| `Tool wear [min]` | continue | capteur |
| `Machine failure` | 0/1 | **cible** |
| `TWF`, `HDF`, `PWF`, `OSF`, `RNF` | 0/1 | modes de panne — **exclus des variables** (fuite) |

**Déséquilibre.** Environ **3,4 % de pannes** (339 cas sur 10 000). Un
classifieur naïf qui prédit toujours « pas de panne » atteint 96,6 %
d'exactitude mais ne détecte aucune panne : c'est la raison pour laquelle
l'exactitude n'est pas la métrique principale.

**Données personnelles.** Aucune. Données physiques synthétiques, pas
d'identifiant d'opérateur, pas de donnée nominative.

### 4.2 Source, reproductibilité et versionnement

- Téléchargement reproductible : `python scripts/download_data.py` récupère
  l'archive officielle UCI et écrit `data/raw/ai4i2020.csv`.
- Les données brutes ne sont **pas** commitées (`.gitignore`), pour ne pas
  gonfler le dépôt et pour respecter la séparation code/données.
- **DVC** versionne la chaîne données → modèle (`Projet/dvc.yaml`,
  `dvc.lock`, `params.yaml`) : l'étage `download` lance le script de
  téléchargement vérifié par SHA-256, l'étage `train` produit
  `models/model.joblib` et `reports/metrics.json`. `dvc repro` rejoue
  uniquement ce qui a changé (code, paramètres, données) ; `dvc metrics show`
  relit les métriques du dernier run. Aucun stockage distant DVC n'est
  configuré : le cache reste local, et `dvc repro` sait tout reconstruire
  depuis l'URL UCI.
- Les modèles entraînés sont hors Git eux aussi : ils se recréent avec
  `dvc repro` ou `python scripts/train.py`.
- Un **générateur synthétique** (`predimaint.data.make_synthetic`) reproduit
  les mêmes colonnes et les mêmes mécanismes de panne pour les tests : la CI
  ne dépend pas du réseau ni d'un fichier de 500 Ko.

### 4.3 Séparation entraînement / test

- **20 % de test isolés avant tout prétraitement** (graine fixée à 42).
- Séparation **stratifiée** sur la cible, pour garder les 3,4 % de pannes
  dans les deux ensembles.
- Les statistiques de normalisation et le seuil de décision sont appris
  **uniquement** sur l'entraînement (et sur un découpage de validation interne).
- AI4I ne contient pas d'historique par machine : les lignes sont
  indépendantes. Si une dimension temporelle apparaissait, la séparation
  devrait respecter l'ordre chronologique (ou grouper par machine) pour éviter
  toute fuite. Ce point est une limite assumée (section 9).

---

## 5. Métriques, baseline et critères d'acceptation

### 5.1 Baselines

| Baseline | Définition | Résultat attendu |
|---|---|---|
| B1 — naïve | Prédire toujours « pas de panne » | Exactitude ≈ 96,6 %, rappel = 0, F1 = 0 |
| B2 — métier/simple | Régression logistique sur les capteurs bruts, sans ingénierie | F1 ≈ 0,40–0,55, rappel insuffisant |

Ces deux baselines sont calculées **par le même script** que le modèle final
(`python scripts/train.py`), pour que la comparaison soit honnête.

### 5.2 Métrique principale

**F2-score** sur la classe panne, complété par le **rappel**. F2 = moyenne
harmonique pondérée où le rappel compte double :

```text
F2 = 5 × (précision × rappel) / (4 × précision + rappel)
```

Justification : un faux négatif coûte beaucoup plus cher qu'un faux positif
(section 2). F2 pénalise sévèrement les pannes manquées, tout en évitant un
modèle qui alerterait en permanence.

Métriques secondaires suivies : précision, F1, PR-AUC (adaptée au
déséquilibre), matrice de confusion, et le **taux de fausses alertes** à seuil
de production.

### 5.3 Critères d'acceptation

| # | Critère | Seuil mesurable | Comment on le mesure |
|---|---|---|---|
| 1 | Rappel sur la classe panne | **≥ 0,85** | jeu de test 20 %, seuil choisi sur validation |
| 2 | F2 sur la classe panne | **≥ 0,80** | idem |
| 3 | Gain vs baseline logistique | **≥ +0,25 de F2** | même jeu de test, même seuil de comparaison |
| 4 | Latence API | **p95 < 150 ms** | 100 requêtes séquentielles sur `/predict` |
| 5 | Disponibilité | **100 % de HTTP 200** sur entrées valides | même test de charge |
| 6 | Tests | **100 % verts en CI** | `pytest` sur GitHub Actions |
| 7 | Traçabilité | chaque run enregistré dans **MLflow** (params, métriques, modèle) | UI MLflow / `mlruns/` |

Tant que le critère 1 ou 2 n'est pas atteint, le modèle n'est pas considéré
comme déployable, même si l'exactitude est flatteuse.

### 5.4 Premiers résultats mesurés (AI4I réel, 09/12/2026)

Découpage : 8 000 cycles d'entraînement, 2 000 de test, 3,39 % de pannes.
Seuil choisi uniquement sur les probabilités de validation croisée (5 plis).

| Modèle | Rappel | F2 | Précision | PR-AUC | Fausses alertes |
|---|---|---|---|---|---|
| B1 — majoritaire | 0,000 | 0,000 | 0,000 | 0,034 | 0,000 |
| B2 — logistique brute (seuil 0,77) | 0,603 | 0,499 | 0,295 | 0,382 | 0,051 |
| **Random Forest (seuil 0,31)** | **0,853** | **0,858** | **0,879** | **0,869** | **0,004** |

Les trois critères sont atteints : rappel 0,853 ≥ 0,85 ; F2 0,858 ≥ 0,80 ;
gain de F2 sur la baseline **+0,359** ≥ +0,25. Sur 68 pannes du jeu de test,
58 sont détectées, 8 fausses alertes sont déclenchées sur 1 924 cycles sains.

**Pourquoi le rappel plafonne autour de 0,85.** Les 10 pannes manquées sont
8 TWF (usure d'outil), 1 HDF et 1 ligne sans mode étiqueté. Or, dans AI4I, une
panne TWF est tirée au hasard parmi les outils dont l'usure dépasse 200 min :
sur 801 cycles à usure ≥ 200, seuls 45 (5,6 %) tombent en panne. Aucune
variable ne permet de distinguer ces 45 lignes des 756 autres. Atteindre un
rappel de 0,85 exige donc de signaler une grande partie des outils très usés,
ce que fait le seuil bas ; monter plus haut ferait chuter la précision.

**À retenir sur le seuil et la calibration.** Les probabilités ne sont pas
calibrées (la forêt est rééquilibrée par `class_weight`) : 0,31 est un **point
de fonctionnement** orienté rappel, pas une probabilité de panne au sens
strict. Le diagnostic de calibration est suivi à chaque entraînement (score de
Brier dans `reports/metrics.json`) : **0,0088** pour la forêt contre **0,0328**
pour la prédiction constante de la prévalence. Globalement, la probabilité
moyenne (0,038) colle à la prévalence du test (0,034), mais les bacs
intermédiaires surévaluent le risque :

| Intervalle de probabilité | Cycles | Probabilité moyenne | Pannes observées |
|---|---|---|---|
| [0,00 ; 0,05) | 1 798 | 0,003 | 0,003 |
| [0,05 ; 0,10) | 54 | 0,074 | 0,019 |
| [0,10 ; 0,20) | 54 | 0,138 | 0,056 |
| [0,20 ; 0,31) | 28 | 0,240 | 0,036 |
| [0,31 ; 0,50) | 7 | 0,402 | 0,286 |
| [0,50 ; 0,70) | 9 | 0,630 | 1,000 |
| [0,70 ; 0,90) | 32 | 0,818 | 0,906 |
| [0,90 ; 1,00] | 18 | 0,941 | 1,000 |

Dans la zone grise (0,05 à 0,31), la probabilité affichée surestime nettement
la fréquence observée : un score de 24 % correspond à environ 4 % de pannes
constatées. Le classement reste bon (PR-AUC 0,869, ROC-AUC 0,971), donc la
décision à seuil n'est pas affectée. On **assume explicitement** de ne pas
appliquer de calibration (Platt/isotone) dans cette version : une
transformation monotone ne change ni le classement ni le F2, mais déplacerait
le seuil et demanderait de refaire la sélection en validation croisée. Si l'on
affichait un « vrai risque en pourcentage » à l'utilisateur, ce serait la
première amélioration à faire.

**Latence mesurée.** Le test de charge `scripts/load_test.py` (100 requêtes
séquentielles sur `/predict`, plus 5 requêtes d'échauffement, API locale avec
le modèle réel de 300 arbres) donne le 16/12/2026 : **100 % de HTTP 200**,
moyenne 54,5 ms, médiane 54,5 ms, **p95 66,8 ms**, p99 82,7 ms, max 87,3 ms.
Le critère p95 < 150 ms est tenu avec une marge d'un facteur ~2. Détail utile :
la forêt est entraînée avec `n_jobs=-1`, mais le chargement du modèle force
`n_jobs=1` pour le service ; sur une requête unitaire, le pool de threads coûte
plus cher que le calcul (environ 88 ms contre 46 ms par prédiction sur le poste
de mesure).

**Variables qui portent le signal** : vitesse de rotation (0,20), couple
(0,19), puissance (0,19), usure (0,13), contrainte usure × couple (0,12).
Les températures comptent moins, sauf pour HDF.

---

## 6. Cahier des charges technique (et où il est réalisé)

| Composant exigé | Spécification | Réalisation dans le dépôt |
|---|---|---|
| Modèle ML + suivi | Pipeline reproductible, MLflow (params, métriques, artefact), DVC pour les données | `src/predimaint/train.py`, `dvc.yaml`, `dvc.lock`, `params.yaml`, `scripts/download_data.py`, `scripts/train.py`, `reports/metrics.json`, MLflow (`mlflow.db`, `mlruns/`) |
| API documentée et sécurisée | FastAPI, `POST /predict`, `GET /health`, `GET /model`, `POST /assistant`, validation Pydantic des plages physiques, clé `X-API-Key`, OpenAPI | `src/predimaint/api.py`, `schemas.py`, `security.py` |
| Interface utilisateur | Streamlit : saisie d'un relevé, probabilité, niveau d'alerte, variables contributives, mode probable, question à l'assistant maintenance | `ui/app.py` |
| Tests | pytest : prétraitement, entraînement, endpoints, cas d'erreur (manquant, hors bornes), assistant, sources | `tests/` (47 tests) |
| Conteneurisation | Dockerfile + `docker-compose.yml` multi-services (API + UI), fiches embarquées dans l'image API | `Dockerfile`, `Dockerfile.ui`, `docker-compose.yml` |
| Assistant RAG (optionnel) | Question en langage naturel sur les fiches, réponse sourcée | **fait** : `src/predimaint/rag.py`, `docs/fiches/` (5 fiches), `POST /assistant`, onglet de l'UI — RAG extractif TF-IDF, sans LLM |
| Test de charge | 100 requêtes séquentielles, 100 % HTTP 200, p95 < 150 ms | `scripts/load_test.py`, job `test-de-charge` de la CI |

### 6.1 Contrat de l'API

`GET /health` (public) :

```json
{"status": "ok", "model_loaded": true, "version": "0.1.0"}
```

`POST /predict` (en-tête `X-API-Key` obligatoire) :

```json
{
  "product_type": "M",
  "air_temperature_k": 298.1,
  "process_temperature_k": 308.6,
  "rotational_speed_rpm": 1551,
  "torque_nm": 42.8,
  "tool_wear_min": 0
}
```

Réponse :

```json
{
  "failure_probability": 0.0,
  "threshold": 0.31,
  "alert_level": "low",
  "prediction": 0,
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
(TWF si usure ≥ 200 min, HDF si écart thermique < 8,6 K et vitesse < 1 380
tr/min, PWF si puissance hors [3 500 ; 9 000] W, OSF si usure × couple > 11 000,
sinon `null`). Ce **n'est pas** une sortie du modèle : c'est une règle
physique qui sert à orienter l'assistant documentaire. Sur l'exemple ci-dessus
avec 240 min d'usure, le score reste bas (0,055, alerte `low`) mais
`likely_mode` vaut `TWF`.

`POST /assistant` (en-tête `X-API-Key` obligatoire) :

```json
{"question": "Comment vérifier la dissipation thermique ?", "failure_mode": "HDF"}
```

Réponse (extrait réel, tronqué) :

```json
{
  "answer": "[HDF · Procédure d'intervention] 1. Réduire la charge ...\n\nSource : hdf-dissipation-thermique.md > Procédure d'intervention",
  "sources": [
    {
      "document": "hdf-dissipation-thermique.md",
      "section": "Procédure d'intervention",
      "mode": "HDF",
      "extrait": "1. Réduire la charge et maintenir la ventilation de post-refroidissement. ...",
      "score": 0.093
    }
  ],
  "mode": "HDF"
}
```

`failure_mode` est facultatif : s'il est fourni, la recherche se limite à la
fiche de ce mode. Si aucun mot de la question n'existe dans le corpus, la
réponse le dit (`sources: []`) plutôt que d'inventer un extrait. `GET /model`
expose enfin le seuil, les métriques, la date d'entraînement et la liste des
variables.

**Plages validées par Pydantic** (valeurs physiques plausibles, pas les
bornes exactes du constructeur) :

| Champ | Unité | Plage |
|---|---|---|
| `air_temperature_k` | K | 250 – 350 |
| `process_temperature_k` | K | 250 – 400 |
| `rotational_speed_rpm` | tr/min | 0 – 10 000 |
| `torque_nm` | N·m | 0 – 500 |
| `tool_wear_min` | min | 0 – 10 000 |

Toute valeur manquante ou hors plage renvoie **422** avec le détail du champ.
Sans clé valide : **401**. Sans modèle chargé : **503** (l'API démarre quand
même, pour que `/health` reste observable).

### 6.2 Configuration

| Variable | Rôle | Défaut |
|---|---|---|
| `PREDIMAINT_API_KEY` | clé attendue dans `X-API-Key` | **obligatoire** |
| `PREDIMAINT_MODEL_PATH` | chemin de l'artefact | `models/model.joblib` |
| `PREDIMAINT_DOCS_DIR` | dossier des fiches de maintenance de l'assistant | `docs/fiches` |
| `PREDIMAINT_LOG_LEVEL` | niveau de journalisation | `INFO` |

Le `.env` est ignoré par Git et par `.dockerignore`.

---

## 7. Architecture et choix technologiques

### 7.1 Schéma

```mermaid
flowchart LR
    A[Capteurs / CSV AI4I] --> B[scripts/download_data.py]
    B --> C[(data/raw - DVC)]
    C --> D[scripts/train.py - features + Random Forest]
    D --> E[MLflow - params, métriques, modèle]
    D --> F[(models/model.joblib)]
    D --> M[reports/metrics.json]
    F --> G[API FastAPI]
    S[(docs/fiches - 5 fiches)] --> Q[Assistant TF-IDF]
    Q --> G
    G --> H[UI Streamlit]
    G --> I[Responsable maintenance]
    H --> I
    J[GitHub Actions] --> K[ruff + pytest + build Docker + test de charge]
    E --> L[Registre / comparaison de runs]
```

### 7.2 Choix, un par un, avec le besoin qu'il couvre

| Choix | Besoin couvert | Pourquoi lui | Alternative écartée |
|---|---|---|---|
| **Python + scikit-learn** | modèle tabulaire | standard, rapide, interprétable, très bien outillé | deep learning : inutile sur 10 000 lignes tabulaires |
| **Random Forest** | interactions non linéaires | robuste au déséquilibre avec `class_weight`, peu de réglage, importance des variables | boosting : plus puissant mais plus lourd à régler pour un premier jet |
| **MLflow** | traçabilité des runs | enregistre params, métriques, artefact et seuil ; UI locale | tableur : pas reproductible |
| **DVC** | versionnement des données | les données ne vont pas dans Git ; DVC pointe vers une version | commit du CSV : dépôt lourd, historique illisible |
| **FastAPI + Pydantic** | API validée et documentée | validation stricte des plages, `/docs` OpenAPI gratuit, rapide | Flask : validation et doc à écrire à la main |
| **Clé `X-API-Key`** | accès restreint | simple, suffisant pour un service interne | OAuth2 complet : surdimensionné ici |
| **Streamlit** | interface métier | formulaire et résultats en quelques lignes, pas de front à maintenir | React : coût de développement injustifié |
| **Docker + compose** | déploiement reproductible | même image partout, deux services déclarés | installation manuelle : dépend de la machine |
| **Assistant TF-IDF extractif** | retrouver la procédure adaptée au mode de panne | 100 % local, aucune clé ni appel externe, réponse toujours sourcée, testable hors ligne | LLM génératif : dépendance externe, hallucination possible, corpus fictif à ne pas réécrire |
| **GitHub Actions** | non-régression | ruff, tests, build, fumée `/health` et test de charge à chaque push | tests seulement en local : pas de garantie |

### 7.3 Topologie de déploiement

Deux conteneurs sur la même machine :

- `api` : FastAPI/uvicorn sur `8000`, modèle monté en lecture seule ;
- `ui` : Streamlit sur `8501`, qui appelle l'API par le réseau interne Docker
  (pas d'accès direct au modèle).

L'API ne contient **pas** le code d'entraînement ni MLflow : l'image de
service reste légère. Elle embarque en revanche `src/`, `ui/` et les cinq
fiches Markdown de `docs/fiches/` (l'assistant les indexe au démarrage, sans
volume supplémentaire à monter). L'interface a **sa propre image** (Streamlit +
requests, sans scikit-learn) : mélanger les deux forcerait une résolution de
dépendances inutile, et Streamlit tire pyarrow qui exige NumPy ≥ 2, alors que
la pile scikit-learn/pandas de l'API est figée sur NumPy 1.26. L'entraînement
se fait sur le poste ou en CI, et le modèle est copié dans le volume
`models/`.

### 7.4 Sécurité et données

- La clé API vient de l'environnement, jamais du code.
- Le modèle est monté en lecture seule (`:ro`).
- Aucune donnée personnelle, aucun appel à une API externe : ni pour les
  prédictions, ni pour l'assistant documentaire (recherche TF-IDF locale).
- Les journaux applicatifs ne contiennent que des identifiants de requête et
  des mesures physiques.

---

## 8. Risques, éthique et confidentialité (8 questions)

**Q1 — Y a-t-il des données personnelles ?**
Non. AI4I 2020 est un jeu synthétique de mesures physiques. Aucun nom,
aucun identifiant d'opérateur, aucune donnée nominative.

**Q2 — Les données sont-elles sensibles ?**
Non au sens RGPD. Les relevés décrivent des machines, pas des personnes. Le
seul risque est industriel : une fuite de courbes de production pourrait
renseigner un concurrent, d'où l'accès restreint par clé.

**Q3 — Quel est l'impact d'une erreur sur les personnes ?**
Un faux négatif peut mener à une casse en production et expose l'opérateur
présent sur la ligne. C'est pour cela que le système **alerte** et ne décide
pas : la validation humaine est obligatoire avant tout arrêt.

**Q4 — Le jeu de données est-il représentatif ?**
Partiellement. AI4I est synthétique et homogène ; un parc réel est hétérogène
(marques, âges, conditions). Les performances mesurées ici sont un plafond
optimiste. Toute mise en production exigerait un réentraînement sur les
données du site et une surveillance de dérive.

**Q5 — Quels impacts opérationnels et économiques ?**
Bénéfice : moins d'arrêts non planifiés si le rappel tient. Risque : trop de
fausses alertes fatiguent les équipes et font perdre du temps de production.
Le seuil de décision est donc un arbitrage métier, pas seulement technique.

**Q6 — Une décision automatisée est-elle prise ?**
Non. Le système produit un score et un niveau d'alerte. Le responsable de
maintenance décide. Aucun arrêt machine n'est déclenché automatiquement.

**Q7 — Des données sortent-elles du périmètre ?**
Non. L'inférence est locale (conteneur). Aucun envoi vers un service tiers.
MLflow reste sur le poste ou le réseau interne.

**Q8 — Quels risques de détournement ?**
Deux scénarios : vol de la clé API (accès en lecture aux scores) et injection
de fausses mesures pour masquer une panne ou provoquer un arrêt. Mitigations :
clé en variable d'environnement, rotation, journalisation des accès, plages
Pydantic, et à terme signature des messages capteurs.

### Synthèse des risques

| Risque | Probabilité | Impact | Mitigation |
|---|---|---|---|
| Faux négatif en production | moyenne | critique | seuil orienté rappel, validation humaine, règles de seuils en secours |
| Dérive du modèle | élevée dans le temps | élevé | suivi des distributions, réentraînement planifié |
| Jeu synthétique non représentatif | certaine au départ | moyen | pilote sur données réelles avant généralisation |
| Fausse alerte répétée | moyenne | moyen | seuil réglable, suivi du taux d'alertes |
| Compromission de la clé | faible | moyen | rotation, journalisation, réseau interne |

---

## 9. Limites et hors périmètre

- **Aide à la décision, pas automatisation.** Le système ne pilote pas
  l'automate programmable et ne déclenche aucun arrêt d'urgence.
- **Pas de RUL.** On prédit une probabilité de panne sur le cycle courant,
  pas une durée de vie restante en heures.
- **Assistant extractif, pas génératif.** L'assistant documentaire retrouve
  des passages par TF-IDF et les cite ; il ne rédige pas de réponse libre et
  n'utilise aucun modèle de langage. Une question reformulée avec d'autres
  mots que ceux des fiches peut donc ne rien retourner. Les cinq fiches sont
  des documents pédagogiques fictifs écrits pour le projet : elles ne
  remplacent pas la documentation du constructeur.
- **Représentativité.** AI4I est synthétique ; les résultats ne se transposent
  pas tels quels à un parc réel.
- **Pas d'historique par machine.** Chaque ligne est un cycle indépendant ;
  une vraie série temporelle demanderait un autre découpage.
- **Seuil unique.** Un seul seuil global ; une exploitation réelle voudrait
  des seuils par type de machine et par coût d'arrêt.
- **Sécurité de niveau projet.** La clé API protège l'accès, mais il n'y a ni
  TLS, ni gestion d'identités, ni rate limiting dans cette version.
- **Probabilités non calibrées.** Le score sert de rang de risque, pas de
  probabilité exacte ; le seuil de 0,31 est un point de fonctionnement. Le
  diagnostic est mesuré (section 5.4, score de Brier 0,0088) et la calibration
  Platt/isotone est la première amélioration à envisager si l'on veut afficher
  un vrai pourcentage de risque.
- **DVC local seulement.** `dvc.yaml` et `dvc.lock` versionnent la chaîne,
  mais aucun stockage distant (S3, SSH) n'est configuré : le cache reste sur
  le poste et la CI ne rejoue pas le pipeline DVC (elle entraîne un petit
  modèle synthétique pour le test de charge).
- **Pas de haute disponibilité.** Un seul conteneur API ; une panne du
  service interrompt les prédictions (les règles de seuils restent locales).

---

## 10. Plan de travail et jalons

| Jalon | Contenu | État |
|---|---|---|
| J1 — Cadrage | sections 1 à 5, choix du jeu de données | **fait** |
| J2 — Socle | dépôt, structure, téléchargement des données, générateur de test, DVC | **fait** (`dvc repro` rejoue download → train) |
| J3 — Modèle | entraînement RF + baselines, métriques, MLflow, diagnostic de calibration | **fait** (seuil 0,31 ; F2 0,858 ; rappel 0,853 ; Brier 0,0088) |
| J4 — Service | API FastAPI, validation, clé, tests, Docker | **fait** (47 tests, `docker compose` validé) |
| J5 — Interface | Streamlit : saisie, score, facteurs, mode probable, assistant | **fait** |
| J6 — CI et durcissement | GitHub Actions : ruff, pytest, build Docker, fumée `/health`, test de charge | **fait** (`Projet — CI` vert ; p95 mesuré 66,8 ms) |
| J7 — RAG (option) | corpus de fiches, recherche, citations | **fait** : 5 fiches, assistant TF-IDF extractif, `POST /assistant`, section dans l'UI, 18 tests dédiés |
| J8 — Documentation | étude finalisée, README, fiches, commentaires | **fait** |

---

## 11. Annexes

### 11.1 Commandes de référence

```bash
# installation (paquet + outils de dev, dont DVC)
pip install -r requirements-dev.txt
pip install -e .

# données seules
python scripts/download_data.py

# chaîne complète données -> modèle -> métriques (DVC)
dvc repro
dvc metrics show

# entraînement seul (écrit models/model.joblib et journalise dans MLflow)
python scripts/train.py --data data/raw/ai4i2020.csv

# API
set PREDIMAINT_API_KEY=changez-moi        # PowerShell : $env:PREDIMAINT_API_KEY="changez-moi"
uvicorn predimaint.api:app --port 8000

# interface
streamlit run ui/app.py

# test de charge (API démarrée)
python scripts/load_test.py --url http://localhost:8000 --api-key changez-moi

# tests et style
pytest -q
ruff check src ui tests scripts

# conteneurs
docker compose up --build
```

### 11.2 Glossaire

- **F2** : moyenne harmonique pondérée, rappel compté double.
- **Rappel** : proportion de vraies pannes détectées.
- **PR-AUC** : aire sous la courbe précision-rappel, adaptée au déséquilibre.
- **Score de Brier** : erreur quadratique moyenne entre probabilité prédite et
  issue observée ; plus il est bas, mieux les probabilités sont calibrées.
- **Calibration (Platt/isotone)** : transformation des scores pour qu'une
  probabilité affichée corresponde à une fréquence observée.
- **RUL** : Remaining Useful Life, durée de vie restante (hors périmètre).
- **RAG** : Retrieval-Augmented Generation, recherche documentaire augmentée.
  Ici la partie génération est remplacée par une citation extractive : on
  parle de RAG extractif.
- **TF-IDF** : pondération des mots par leur fréquence dans un passage et leur
  rareté dans le corpus ; base de la recherche de l'assistant.
- **Dérive** : décalage entre les données de production et celles
  d'entraînement.

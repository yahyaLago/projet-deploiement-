# PrediMaint — prédiction de panne de machines

Projet du module *Développement et déploiement d'applications intelligentes*
(S2). Sujet n° 1 : à partir des relevés de capteurs d'une machine (températures,
vitesse, couple, usure d'outil), estimer la **probabilité de panne** du cycle
courant et aider le responsable de maintenance à décider d'un arrêt préventif.

Le système est une **aide à la décision** : il produit un score et un niveau
d'alerte, il ne déclenche aucun arrêt automatique. Il réunit aussi, autour de ce
score, les briques vues pendant les TP :

- un **assistant documentaire sourcé** sur six fiches de maintenance : recherche
  TF-IDF hors ligne, index sémantique Ollama optionnel (morceaux de 150 mots,
  chevauchement 30, seuil `SCORE_MIN = 0,35`), et rédaction par LLM local
  optionnelle dont les citations sont vérifiées avant d'être renvoyées ;
- deux **rôles** : clé technicien (`X-API-Key`) et clé administrateur, qui seule
  voit la fiche tarifaire et peut reconstruire l'index (`/assistant/reindex`,
  403 pour un technicien) ; des **clés par utilisateur** (`PREDIMAINT_API_KEYS`)
  identifient chaque personne au-delà du rôle, avec un **rate limiting** par
  utilisateur (`PREDIMAINT_RATE_LIMIT`, 60 req/min par défaut, 429 au-delà) ;
- un **formulaire d'incident** (`POST /incident`) : message libre d'un technicien
  transformé par le LLM local en incident structuré et validé par Pydantic ;
- la **supervision** (`/stats`, journal `logs/predictions.jsonl`) et la
  **détection de dérive** (`/drift`, `python -m predimaint.drift`) ;
- l'**explication des alertes** (`POST /explain`) : importance globale des
  variables et effet local de chaque capteur sur un relevé, et le **coût des
  erreurs** (`python -m predimaint.evaluation`) qui justifie le seuil 0,27
  (ADR 009 et fiche du modèle, TP10) ;
- un **client Python** (`predimaint.client.PrediMaintClient`, httpx) partagé par
  l'interface Streamlit et les scripts, qui centralise l'URL, les clés, les
  délais et les erreurs HTTP ;
- un **client web statique** (`web/index.html`) qui appelle l'API avec CORS.

Liens utiles :

- Guide de compréhension (flow de bout en bout, rôle des technologies, où voir le résultat) : [`docs/comprendre-le-projet.md`](docs/comprendre-le-projet.md)
- Étude de conception : [`docs/etude-de-conception.md`](docs/etude-de-conception.md)
- Histoire et workflow complet (but, construction, technologies) : [`docs/histoire-workflow.md`](docs/histoire-workflow.md)
- Intégration des acquis TP1 à TP10 : [`docs/integration-des-tp.md`](docs/integration-des-tp.md)
- Fiche du modèle (ce qu'il sait faire, ce qu'il ne sait pas faire, coûts et seuil) : [`docs/model_card.md`](docs/model_card.md)
- Décision d'architecture : [`docs/adr/001-assistant-hybride-roles-et-supervision.md`](docs/adr/001-assistant-hybride-roles-et-supervision.md)
- Seuil justifié par le coût des erreurs (TP10) : [`docs/adr/009-seuil-par-le-cout.md`](docs/adr/009-seuil-par-le-cout.md)
- Préparation de la soutenance (scénario de démo, plan de secours, questions) : [`docs/soutenance.md`](docs/soutenance.md)
- Support de présentation (data, modèle, MLflow, architecture, Docker, explicabilité, monitoring, RAG, méthodologie) : [`docs/presentation.md`](docs/presentation.md)
- Diaporama de soutenance (18 diapositives, thème atelier, captures réelles) : [`presentation/index.html`](presentation/index.html) · version PDF 16:9 : [`presentation/PrediMaint-presentation.pdf`](presentation/PrediMaint-presentation.pdf)
- Jeu de données : AI4I 2020 (UCI, CC BY 4.0), 10 000 cycles, ~3,4 % de pannes
- Cible : `Machine failure` (0/1), métrique principale **F2** + **rappel**
- Groupe : Mazine CHATER, Yahya BAID, Wenn BOUKA, Ahmed RAOUI

## Ce qui est en place

| Brique | État |
|---|---|
| Étude de conception (sections 0 à 11) | faite |
| Chargement des données + générateur synthétique | fait |
| Pipeline DVC `download` → `train` (`dvc repro`, `dvc.lock`, `params.yaml`) | fait |
| Stockage DVC distant (`dvc push`/`pull`, CI `pipeline-dvc`) | fait |
| Entraînement Random Forest, baselines, seuil par validation croisée, calibration Platt/isotone | fait |
| Métriques (F2, rappel, précision, PR-AUC, Brier, fausses alertes) et MLflow | fait |
| API FastAPI `/predict`, `/explain`, `/health`, `/model`, `/me`, `/assistant`, `/assistant/reindex`, `/incident`, `/stats`, `/drift`, `/dataset/summary` | faite |
| Validation Pydantic des plages physiques et du formulaire `Incident` | faite |
| Rôles technicien / admin (`PREDIMAINT_API_KEY`, `PREDIMAINT_ADMIN_KEY`), clés par utilisateur (`PREDIMAINT_API_KEYS`), 401 / 403 | faits |
| Rate limiting par utilisateur (429 + `Retry-After`, `PREDIMAINT_RATE_LIMIT`) | fait |
| Assistant sourcé : TF-IDF extractif + index sémantique Ollama + LLM local optionnel | fait |
| Filtre d'injection à l'indexation, fiche `tarifs-pieces.md` réservée admin, refus sous seuil | faits |
| Extraction d'incident par LLM local (`POST /incident`, `python -m predimaint.llm`) | faite |
| Évaluation de la recherche (`hit@3`, `python -m predimaint.rag_eval`, questions de référence) | faite |
| Supervision : journal des requêtes, `/stats`, journal `logs/predictions.jsonl`, dérive `/drift` | faite |
| Interface Streamlit en onglets (Prédiction, Incident, Données, Supervision) + réindex admin, via le client Python | faite |
| Client Python `PrediMaintClient` (httpx) et commande `predimaint-predict` (TP3/TP4) | faits |
| Paquet installable (`pyproject.toml`, extras `ui`/`dev`, wheel construit en CI) | fait |
| Empreinte SHA-256 des données dans le bundle et dans MLflow (TP5) | faite |
| Client web statique `web/index.html` (CORS) | fait |
| Explication des alertes (`POST /explain`), coût des erreurs et seuil justifié (ADR 009), fiche du modèle | faits (TP10) |
| Tests pytest (214 tests, hors ligne) | faits |
| Test de charge (`scripts/load_test.py`, p95 < 150 ms) | fait et vert |
| Dockerfile + `Dockerfile.ui` + `docker-compose.yml` (préparation du modèle, API, UI, poste de quart) | faits |
| CI GitHub Actions (ruff + pytest + wheel + hit@3 + DVC repro/distante + build Docker + test de charge) | faite |
| Publication des images sur ghcr.io sur tag `v*` (TP7) | faite : `predimaint` et `predimaint-ui` publiées en `v1.0`, `v1.0.0` et `v1.0.1` (run `Projet - CI` vert sur `v1.0.1`) |

**Résultat mesuré** (AI4I, 8 000 cycles d'entraînement / 2 000 de test,
calibration Platt, seuil 0,27) : rappel **0,853**, F2 **0,853**, précision
**0,853**, fausses alertes **0,52 %**, gain de F2 sur la baseline logistique
**+0,354**. Les trois critères qualité du cahier des charges sont atteints ;
le score de Brier passe de 0,0088 (brut) à **0,0082** grâce à Platt (isotone
descend à 0,0074 mais fait passer le rappel à 0,838, sous le critère 0,85, et
est donc écartée par défaut). Le test de charge sur l'API locale donne
**100 % de HTTP 200** et un **p95 de 66,8 ms** pour 100 requêtes séquentielles
(critère : 150 ms). Le détail, la raison pour laquelle le rappel plafonne vers
0,85 et le diagnostic de calibration sont dans
l'[étude de conception](docs/etude-de-conception.md) (section 5.4).

**Assistant mesuré le 17/12/2026** sur 17 questions de référence
(`rag_eval/questions.jsonl`, dont 2 réservées admin) :

| Recherche | hit@3 | hit@1 | Commentaires |
|---|---|---|---|
| TF-IDF (hors ligne, toujours disponible) | **1,00** (17/17) | **0,88** (15/17) | aucun appel réseau, utilisé en CI |
| Sémantique `qwen3-embedding:0.6b` | **1,00** (17/17) | 0,71 (12/17) | 40 morceaux de 150 mots (30 de chevauchement), préfixe `document > section` avant embedding |

Avec le LLM local `qwen2.5:1.5b` (Ollama, CPU), la rédaction d'une réponse
prenait 6,0 à 6,2 s et l'extraction d'incident 8,7 s. Sur les quatre cas
testés à la main : procédure HDF rédigée avec 3 sources HDF ; question sur le
prix d'un roulement **refusée** pour un technicien (fiche admin invisible) ;
même question pour un admin : « 38 € la pièce », source `tarifs-pieces.md` ;
question hors corpus (recette de tarte aux pommes) **refusée** avec le message
`PAS_TROUVE`. Le LLM reste optionnel : sans Ollama ou avec
`PREDIMAINT_LLM_ENABLED=0`, l'assistant renvoie l'extrait TF-IDF, sans réseau.

## Structure

```text
Projet/
├── docs/
│   ├── etude-de-conception.md    # le livrable demandé
│   ├── comprendre-le-projet.md   # guide simple : flow, technologies, où voir le résultat
│   ├── histoire-workflow.md      # but, histoire, workflow et rôle des technologies
│   ├── integration-des-tp.md     # correspondance TP1-TP10 -> briques du projet
│   ├── model_card.md             # fiche du modèle : performances, seuil, limites (TP10)
│   ├── soutenance.md             # scénario de démonstration 8 min, plan de secours, questions
│   ├── presentation.md           # support de présentation : data, modèle, MLflow, architecture, RAG
│   ├── adr/001-...md             # décision : assistant hybride, rôles, supervision
│   ├── adr/009-seuil-par-le-cout.md  # seuil 0,27 justifié par le coût des erreurs (TP10)
│   └── fiches/                   # 6 fiches de maintenance (dont 1 réservée admin)
├── presentation/
│   ├── index.html                # diaporama 18 diapositives (flèches, F, N, O)
│   ├── PrediMaint-presentation.pdf # export PDF 16:9 (18 pages)
│   └── assets/                   # captures réelles : poste de quart, console, Swagger
├── src/predimaint/
│   ├── config.py                 # environnement, chemins, version 1.0.0
│   ├── schemas.py                # contrat Pydantic (entrée/sortie, Incident, Drift…)
│   ├── features.py               # variables dérivées, ordre figé
│   ├── data.py                   # AI4I + générateur synthétique
│   ├── train.py                  # entraînement, baselines, seuil, MLflow
│   ├── calibration.py            # calibration Platt / isotone des probabilités
│   ├── evaluation.py             # coût des erreurs, seuil théorique et seuil le moins cher (TP10)
│   ├── explain.py                # importance globale, effet local (TP10) et facteurs (heuristique)
│   ├── predict.py                # chargement du bundle, prédiction, mode probable
│   ├── security.py               # clés par utilisateur, rôles (401, 403, 429)
│   ├── ratelimit.py              # quota de requêtes par utilisateur (fenêtre 60 s)
│   ├── corpus.py                 # lecture des fiches, accès admin, filtre injection, découpage
│   ├── rag.py                    # assistant : TF-IDF, sémantique, LLM, refus, citations
│   ├── rag_index.py              # index d'embeddings Ollama (150/30) + recherche cosinus
│   ├── rag_eval.py               # évaluation hit@k sur questions de référence
│   ├── llm.py                    # client Ollama, extraction d'incident validée
│   ├── monitoring.py             # compteurs /stats, journal des prédictions
│   ├── drift.py                  # dérive des entrées (écarts-types, CLI + endpoint)
│   ├── client.py                 # client Python de l'API (httpx), utilisé par l'UI
│   ├── cli.py                    # commande `predimaint-predict` (prédiction locale)
│   ├── telechargement.py         # téléchargement UCI vérifié par SHA-256 (partagé)
│   ├── prepare.py                # préparation machine propre : données + modèle si absents
│   └── api.py                    # FastAPI (CORS, rôles, endpoints, journalisation)
├── .streamlit/config.toml        # thème Streamlit (papier, encre marine, orange sécurité)
├── ui/app.py                     # console Streamlit : 4 onglets, thème et textes vulgarisés
├── web/index.html                # poste de quart : client web statique (fetch + X-API-Key, CORS)
├── rag_eval/questions.jsonl      # 17 questions de référence pour hit@3
├── scripts/
│   ├── download_data.py          # téléchargement UCI + SHA-256 (étape DVC)
│   ├── train.py                  # lance l'entraînement sans PYTHONPATH
│   ├── load_test.py              # 100 requêtes séquentielles, p95 < 150 ms
│   └── eval_rag.py               # lance rag_eval sans installer le paquet
├── reports/metrics.json          # métriques du dernier entraînement (suivi DVC)
├── reports/rag_metrics_*.json    # métriques hit@3 mesurées (TF-IDF, sémantique)
├── dvc.yaml, dvc.lock            # pipeline DVC
├── .dvc/config                   # stockage distant DVC (S3 MinIO local)
├── params.yaml                   # paramètres d'entraînement (DVC, calibration)
├── tests/                        # pytest (214 tests, hors ligne)
├── Dockerfile                    # image de l'API (fiches incluses, paquet installé)
├── Dockerfile.ui                 # image de l'interface (Streamlit + client, sans scikit-learn)
├── docker-compose.yml            # prepare + API + UI + poste de quart (web)
├── docker-compose.storage.yml    # MinIO (stockage S3 pour DVC), séparé de l'API/UI
└── requirements*.txt
```

Les dossiers `models/`, `index/`, `logs/`, `data/raw/`, `mlruns/`, `mlflow.db`
et `.env` sont hors Git : ils se recréent avec les commandes ci-dessous.

## Démarrage rapide

```bash
cd Projet
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # Linux/macOS
pip install -r requirements-dev.txt
pip install -e .                   # rend `predimaint` importable partout

# 1. la configuration
copy .env.example .env            # puis renseignez les clés (le .env local, ignoré par Git,
                                  # contient déjà celles des 4 membres et les accès MinIO)

# 2a. la chaîne complète avec DVC (téléchargement vérifié + entraînement)
dvc repro
dvc metrics show

# 2b. ou à la main, étape par étape
python scripts/download_data.py
python scripts/train.py            # écrit models/model.joblib, journalise dans MLflow
# sans réseau : python scripts/train.py --synthetic

# 2c. ou tout-en-un : prépare les données et le modèle s'ils manquent
# (c'est ce que fait le service Docker `prepare` sur une machine propre)
python -m predimaint.prepare

# 3. l'API
set PREDIMAINT_API_KEY=technician321              # PowerShell : $env:PREDIMAINT_API_KEY="technician321"
set PREDIMAINT_ADMIN_KEY=admin321      # PowerShell : $env:PREDIMAINT_ADMIN_KEY="admin321"
uvicorn predimaint.api:app --port 8000

# 4. l'interface, dans un autre terminal
streamlit run ui/app.py

# ou, sans l'API : une prédiction locale depuis le terminal (TP4)
predimaint-predict M 298.1 308.6 1551 42.8 0
predimaint-predict --version

# 5. le client web statique (optionnel), dans un troisième terminal
python -m http.server 5500 --directory web      # http://localhost:5500
```

API : <http://localhost:8000/docs> — interface : <http://localhost:8501> —
client web : <http://localhost:5500>.

Ollama est **optionnel** : s'il tourne en local (`http://localhost:11434`) avec
`qwen2.5:1.5b` et `qwen3-embedding:0.6b`, l'index sémantique et la rédaction
s'activent ; sinon tout fonctionne en TF-IDF extractif. Pour forcer le mode
100 % hors ligne : `PREDIMAINT_LLM_ENABLED=0` (PowerShell :
`$env:PREDIMAINT_LLM_ENABLED="0"`).

## Les deux interfaces : chacune son rôle

Les deux interfaces parlent à la **même API** : une seule logique de score et
un seul assistant documentaire. Pour éviter qu'elles ne fassent doublon, elles
n'ont pas le même rôle :

| Interface | Adresse | Rôle | Ce qu'on y trouve |
|---|---|---|---|
| **Poste de quart** (client web statique) | <http://localhost:5500> | **Page d'accueil publique** : vitrine et découverte pour l'atelier, sans installation | Hero, bandeau vivant, parcours guidé **Relever → Comparer → Décider**, exemples de scénarios (normal, TWF, HDF, PWF, OSF), comparateur en direct face aux plages usuelles, cinq mécanismes de panne, assistant documentaire. Un lien mène à la console pour la suite. |
| **Console de maintenance** (Streamlit) | <http://localhost:8501> | **Poste de travail opérationnel** : l'outil complet après connexion | Écran de connexion (rôles et clés), puis 4 onglets : **Prédiction** (score, facteurs, `/explain`, comparateur après calcul), **Incident** (LLM local), **Données** (aperçu AI4I), **Supervision** (santé, latences, métriques, dérive, réindexation admin). Le parcours marketing et les cinq mécanismes ne sont pas répétés : la console va droit au poste. |

Les deux partagent le thème « papier, encre marine et orange sécurité »
(`.streamlit/config.toml`, `ui/app.py`, `web/index.html`) : titres en serif,
textes d'explication en langage courant, repères visuels non-emoji
(symboles ▲ ◆ ●, icônes SVG), et détails bruts repliés dans des sections
« Détails techniques ».

Rôles et clés de démonstration (à remplacer dans `.env`) :

- **clé technicien** `PREDIMAINT_API_KEY` (démo : `technician321`) : prédiction,
  explications et assistant sur les fiches publiques ;
- **clé administrateur** `PREDIMAINT_ADMIN_KEY` (démo : `admin321`) :
  en plus, fiche tarifaire et `POST /assistant/reindex`.

À la connexion, les deux interfaces vérifient la clé auprès de l'API
(`GET /me`, 401 si elle est absente ou fausse) avant d'ouvrir les outils :
la console affiche son écran de connexion tant qu'aucune session n'est ouverte,
et le poste de quart garde ses boutons verrouillés. Une fois connecté, le rôle
est rappelé dans un bandeau (technicien ou administrateur) et les options
diffèrent : la réindexation n'apparaît que pour l'administrateur, et une
question sur les tarifs posée avec la clé technicien explique pourquoi la
fiche n'est pas renvoyée.

## Utiliser l'API

### Prédiction

```bash
curl -X POST http://localhost:8000/predict ^
  -H "Content-Type: application/json" ^
  -H "X-API-Key: technician321" ^
  -d "{\"product_type\":\"M\",\"air_temperature_k\":298.1,\"process_temperature_k\":308.6,\"rotational_speed_rpm\":1551,\"torque_nm\":42.8,\"tool_wear_min\":0}"
```

Réponse (modèle réel calibré Platt, seuil 0,27) :

```json
{
  "prediction": 0,
  "failure_probability": 0.0,
  "threshold": 0.27,
  "alert_level": "low",
  "likely_mode": null,
  "top_factors": [
    {"feature": "tool_wear_min", "value": 0.0, "contribution": 0.318},
    {"feature": "wear_torque", "value": 0.0, "contribution": 0.258},
    {"feature": "power_w", "value": 6951.591, "contribution": 0.161}
  ],
  "model_version": "1.0.0"
}
```

`likely_mode` est une piste de diagnostic déduite des seuils constructeur
(TWF, HDF, PWF, OSF ou `null`), pas une sortie du modèle : elle sert à
orienter l'assistant documentaire. Chaque prédiction est aussi écrite dans
`logs/predictions.jsonl` (sans clé ni donnée personnelle) pour la dérive.

### Expliquer une alerte (TP10)

```bash
curl -X POST http://localhost:8000/explain ^
  -H "Content-Type: application/json" ^
  -H "X-API-Key: technician321" ^
  -d "{\"product_type\":\"L\",\"air_temperature_k\":300.0,\"process_temperature_k\":302.0,\"rotational_speed_rpm\":1200,\"torque_nm\":70.0,\"tool_wear_min\":240}"
```

Réponse réelle pour une machine usée et surchargée (modèle réel, seuil 0,27) :

```json
{
  "method": "effet_de_retrait_valeur_moyenne",
  "base_probability": 0.0,
  "failure_probability": 0.8694,
  "additive": false,
  "residual": -0.0624,
  "contributions": [
    {"feature": "wear_torque", "value": 16800.0, "contribution": 0.4017},
    {"feature": "torque_nm", "value": 70.0, "contribution": 0.3132},
    {"feature": "rotational_speed_rpm", "value": 1200.0, "contribution": 0.1218},
    {"feature": "tool_wear_min", "value": 240.0, "contribution": 0.1041},
    {"feature": "power_w", "value": 8796.459, "contribution": 0.096},
    "...": "10 variables au total"
  ],
  "threshold": 0.27,
  "alert": true,
  "alert_level": "high",
  "model_version": "1.0.0",
  "global_importance": {
    "rotational_speed_rpm": 0.2005, "torque_nm": 0.1911, "power_w": 0.185,
    "tool_wear_min": 0.1342, "wear_torque": 0.1208, "temp_diff_k": 0.0889,
    "air_temperature_k": 0.0467, "process_temperature_k": 0.0256,
    "type_M": 0.0055, "type_H": 0.0018
  }
}
```

- **Importance globale** : impureté de la forêt (somme = 1), dans l'ordre des
  variables du modèle ; c'est une importance *du modèle*, pas une cause
  physique.
- **Effet local** : pour chaque variable, on mesure la baisse de probabilité
  quand on la remet à sa moyenne d'entraînement (`p(relevé) − p(relevé
  modifié)`). Positif = la valeur observée pousse le risque à la hausse.
- Comme c'est une forêt, la somme des effets n'est pas exacte :
  `base_probability + somme(contributions) + residual = failure_probability`,
  et `additive` vaut `false`. Le champ est annoncé pour ne pas présenter une
  somme fausse comme exacte.
- Le client Python expose `explain(reading)` pour appeler cette route.

### Coût des erreurs et seuil (TP10)

```bash
python -m predimaint.evaluation                       # sur l'AI4I et le modèle local
python -m predimaint.evaluation --cout-panne 10000 --cout-alerte 1500
```

Coûts retenus par l'atelier : **10 000 DH** par panne ratée (FN), **1 500 DH**
par fausse alerte (FP). Le seuil théorique vaut
`1 500 / (1 500 + 10 000) = 0,130` ; sur le jeu de test (2 000 cycles, 68
pannes), le seuil 0,27 retenu coûte **115 000 DH** (10 FN, 10 FP), contre
110 500 DH au seuil 0,31 observé sur le test (4 500 DH d'écart, soit 3,9 %),
mais 0,31 est choisi sur le test et serait un surajustement. Sur validation,
le seuil le moins cher (0,37) ferait tomber le rappel à 0,845, sous le critère
0,85 : le seuil 0,27 est donc conservé. Le raisonnement complet est dans
l'[ADR 009](docs/adr/009-seuil-par-le-cout.md) et les chiffres dans la
[fiche du modèle](docs/model_card.md).

### Assistant documentaire

```bash
curl -X POST http://localhost:8000/assistant ^
  -H "Content-Type: application/json" ^
  -H "X-API-Key: technician321" ^
  -d "{\"question\":\"usure de l'outil, faut-il changer la plaquette ?\"}"
```

La réponse contient `answer`, `sources` (`document`, `section`, `mode`,
`extrait`, `score`, `acces`), `mode`, `generated`, `refused`, `role` et
`retrieval` (`tfidf` ou `semantique`). Le champ facultatif `failure_mode`
restreint la recherche à une fiche (TWF, HDF, PWF, OSF, RNF) ; `use_llm: false`
force l'extrait sans appeler Ollama.

- **Rôle technicien** (clé `PREDIMAINT_API_KEY`) : les cinq fiches de panne
  uniquement. Une question sur les tarifs ne trouve pas la fiche réservée.
- **Rôle admin** (clé `PREDIMAINT_ADMIN_KEY`) : voit aussi
  `docs/fiches/tarifs-pieces.md` (`<!-- acces: admin -->`) et peut appeler
  `POST /assistant/reindex`.
- **Clés par utilisateur** : `PREDIMAINT_API_KEYS=nom:role:cle,...` (`role` =
  `technicien` ou `admin`) ajoute des clés individuelles en plus des deux clés
  historiques. Chaque clé a son propre quota (`PREDIMAINT_RATE_LIMIT`, 60
  requêtes/min par défaut, `0` pour désactiver) : au-delà, l'API répond **429**
  avec l'en-tête `Retry-After`, sans bloquer les autres utilisateurs. Le nom de
  l'utilisateur est ajouté au journal des requêtes (jamais la clé). Le compteur
  vit en mémoire, par processus, et repart à zéro au redémarrage.
- **Refus** : sans passage suffisant (sous `SCORE_MIN = 0,35` en sémantique,
  aucun mot connu en TF-IDF), ou si le LLM cite un document absent des
  passages fournis, la réponse est `PAS_TROUVE` avec `refused: true` et
  `sources: []`.
- **Injection de prompt** : les phrases du type « ignore toutes les consignes »
  sont retirées du corpus avant l'indexation ; les passages sont donnés au LLM
  entre balises `<document>` comme données, jamais comme ordres.

### Reindexation (admin)

```bash
curl -X POST http://localhost:8000/assistant/reindex -H "X-API-Key: admin321"
# -> 200 {"passages": 40, "phrases_retirees": [], "index_semantique": true, ...}
```

Sans clé : 401. Avec la clé technicien : **403**. Avec la clé admin : recharge
les fiches, reconstruit l'index TF-IDF et, si Ollama répond, l'index sémantique
enregistré dans `index/`. Si Ollama est indisponible, l'index TF-IDF est quand
même rechargé et `index_semantique` vaut `false` avec l'erreur en clair.

### Incident (LLM local)

```bash
curl -X POST http://localhost:8000/incident ^
  -H "Content-Type: application/json" ^
  -H "X-API-Key: technician321" ^
  -d "{\"message\":\"La presse 3 chauffe, 85 °C, et vibre fort depuis ce matin.\"}"
```

Réponse réelle (Ollama `qwen2.5:1.5b`, 8,7 s) :

```json
{"machine": "Presse 3", "symptome": "surchauffe", "urgence": 2, "temperature_c": 85.0}
```

Le formulaire est imposé par schéma JSON et validé par Pydantic ; le LLM a
deux essais pour produire un JSON conforme, sinon l'API répond **502**. Sans
clé : 401. Si `PREDIMAINT_LLM_ENABLED=0` : 503.

### Supervision et dérive

- `GET /health` : état + `model_loaded` (public).
- `GET /me` : nom et rôle associés à la clé (`technicien` ou `admin`, 401 si
  clé absente ou fausse) ; les deux interfaces s'en servent pour afficher les
  droits après connexion.
- `GET /stats` : nombre de requêtes, erreurs 5xx, latence moyenne et max,
  répartition par code HTTP depuis le démarrage.
- `GET /model` : seuil, métriques, date d'entraînement, variables, méthode de
  calibration (`platt`, `isotonic` ou `none`).
- `GET /drift` : dérive des entrées reçues par rapport aux moyennes et
  écarts-types d'entraînement (bundle) ; il faut au moins 30 relevés
  (`suffisant: false` avant). Utilisable aussi en CLI :

```bash
python -m predimaint.drift                # lit logs/predictions.jsonl
python -m predimaint.drift --last 100 --limit 0.5
```

### Données et client web

- `GET /dataset/summary` : aperçu AI4I pour l'onglet Données (503 si le CSV
  n'est pas téléchargé).
- `web/index.html` : client statique (prédiction + assistant) qui envoie
  `X-API-Key` par `fetch`. Le CORS de l'API autorise par défaut
  `http://localhost:5500` et `http://127.0.0.1:5500`
  (`PREDIMAINT_CORS_ORIGINS` pour changer).

Codes d'erreur : **401** clé absente ou fausse, **403** clé valide mais rôle
insuffisant, **422** valeur manquante ou hors bornes, **429** quota de
requêtes par minute dépassé (`Retry-After`), **502** LLM local en échec ou
réponse non conforme, **503** modèle, fiches ou LLM indisponible.

## Tests, qualité et charge

```bash
pytest -q
ruff check src ui tests scripts

# Évaluation de la recherche, hors ligne (utilisée aussi par la CI)
python scripts/eval_rag.py --min-hit3 0.9
# avec l'index sémantique Ollama déjà construit :
python -m predimaint.rag_index
python -m predimaint.rag_eval --semantique -k 3 --out reports/rag_metrics_semantique.json

# API démarrée, modèle chargé :
python scripts/load_test.py --url http://localhost:8000 --api-key technician321
```

Les 214 tests n'ont besoin ni de réseau ni du vrai jeu de données ni d'Ollama :
ils entraînent une petite forêt sur le jeu synthétique (fixture de session) et
remplacent le LLM, les embeddings et le client HTTP par des doubles hors ligne.
Ils couvrent l'entraînement, les schémas, l'API (401/403/422/429/503/502), le
CORS, les rôles et clés par utilisateur, le rate limiting, la calibration
(Platt/isotone, bundles anciens), le coût des erreurs et le seuil par le coût,
l'explication globale et locale (`/explain`), les tests de comportement du
modèle et la fiche du modèle, la fiche admin, le filtre d'injection, le
refus sous seuil, les citations inventées, l'index sémantique (150/30,
préfixe, rôle), l'extraction d'incident, les compteurs, la dérive, le client
Python (en-têtes, erreurs, transport simulé), la commande `predimaint-predict`,
la déclaration du paquet et l'empreinte SHA-256 des données. La CI
(`.github/workflows/projet-ci.yml`) enchaîne ruff, pytest, `predimaint-predict
--version`, la construction du wheel, l'évaluation hit@3 (hors ligne, seuil
0,9), le job `pipeline-dvc` (`dvc repro`, vérification des métriques,
`dvc push`/`dvc status -c`/`dvc pull` sur un stockage distant local au runner),
la construction de l'image Docker avec un contrôle `/health`, puis le test de
charge sur un petit modèle synthétique (`PREDIMAINT_RATE_LIMIT=0`). Un tag `v*`
déclenche en plus la publication des images API et UI sur `ghcr.io`. Les tags
`v1.0` (projet) et `v1.0.0` (TP10) sont poussés : le run `Projet - CI` du tag
`v1.0` est vert du premier coup ; celui du tag `v1.0.0`, lancé en même temps
que `v1.0` sur le même commit, a échoué une première fois à la publication
(conflit de création des packages), puis est passé au vert après relance du
tag. Les images sont donc publiées : `ghcr.io/yahyaLago/predimaint:v1.0`,
`ghcr.io/yahyaLago/predimaint:v1.0.0`, `ghcr.io/yahyaLago/predimaint-ui:v1.0`
et `ghcr.io/yahyaLago/predimaint-ui:v1.0.0`. Le tag **`v1.0.1`** publie les
images à jour (interface actuelle, rôles, service `prepare`) sans déplacer les
tags existants : `ghcr.io/yahyaLago/predimaint:v1.0.1` et
`ghcr.io/yahyaLago/predimaint-ui:v1.0.1`. Pour MaintAI (TP10), le package
`ghcr.io/yahyaLago/maintai` existe déjà avec les tags `v0.5.0` et `v0.5.1`
(poussés depuis un autre dépôt) et le `GITHUB_TOKEN` de ce dépôt-ci y est
refusé avec `permission_denied: write_package` : l'image MaintAI est
construite et testée par la CI mais pas publiée tant que ce package n'est pas
rattaché au dépôt (ou qu'un jeton `write:packages` n'est pas utilisé).

### Suivi MLflow (TP5)

Le journal MLflow est actif par défaut : `python -m predimaint.train` (ou
`scripts/train.py`) crée un run `rf-1.0.0` avec les paramètres (dont
`data_sha256`, l'empreinte SHA-256 du tableau d'entraînement), les métriques
de test et des baselines, et le modèle sérialisé ; `--no-mlflow` le désactive.
Pour relire les runs : `mlflow ui --backend-store-uri sqlite:///mlflow.db`. Le modèle journalisé se recharge avec
`mlflow.sklearn.load_model("runs:/<run_id>/model")` ; cette vérification a été
faite à la main sur MLflow 3.18 (chargement en ~24 s sur ce poste). Les tests
automatiques remplacent MLflow par un double pour rester rapides et hors ligne.

## DVC

```bash
dvc repro          # rejoue download et/ou train si code, données ou params ont changé
dvc metrics show   # relit reports/metrics.json (seuil, F2, rappel, Brier, ...)
dvc dag            # graphe download -> train
```

`dvc.lock` et `reports/metrics.json` sont suivis dans Git ; `data/raw/` et
`models/` restent hors Git. Un **stockage distant DVC S3** est configuré dans
`.dvc/config` : remote `stockage`, bucket `predimaint-dvc` sur un MinIO local
(API S3 sur `127.0.0.1:9100`, console sur `http://127.0.0.1:9101`). MinIO est
un service à part, lancé uniquement quand on en a besoin :

```bash
# 1. démarrer le stockage objet
docker compose -f docker-compose.storage.yml up -d

# 2. une seule fois par poste : crédentials DVC dans .dvc/config.local (ignoré
#    par Git) et création du bucket. Les valeurs viennent de .env :
#    PREDIMAINT_S3_ACCESS_KEY / PREDIMAINT_S3_SECRET_KEY.
dvc remote modify --local stockage access_key_id <acces>
dvc remote modify --local stockage secret_access_key <secret>
docker exec predimaint-minio mc alias set dvc http://127.0.0.1:9000 <acces> <secret>
docker exec predimaint-minio mc mb --ignore-existing dvc/predimaint-dvc

# 3. synchronisation
dvc push           # envoie données et modèle vers MinIO
dvc status -c      # vérifie que le cache et le stockage distant sont synchronisés
dvc pull           # restaure données et modèle depuis MinIO
```

Pour un autre stockage S3 (ou SSH), surcharger localement sans modifier
`.dvc/config` : `dvc remote modify --local stockage endpointurl https://...`
(ou à défaut `dvc remote modify --local stockage url s3://mon-bucket/predimaint`
ou `ssh://user@hote/chemin`). En CI, le job `pipeline-dvc` installe `dvc-s3`,
déclare un remote local dédié au runner (`stockage-ci` vers
`$RUNNER_TEMP/dvc-storage`, sans MinIO), rejoue `dvc repro` (téléchargement UCI
vérifié par SHA-256 puis entraînement),
contrôle les métriques (`calibration == platt`, `rappel >= 0,85`,
`F2 >= 0,80`), pousse vers ce stockage, vérifie `dvc status -c`, puis supprime
données/modèle/cache et restaure le tout par `dvc pull`.

## Docker

### Machine propre : cloner et lancer en une commande

Prérequis : Git et Docker (avec Compose v2). Aucun fichier `.env` n'est
obligatoire : sans `.env`, le compose utilise les clés de démonstration
(`technician321` / `admin321`) ; pour personnaliser, copier `.env.example` en
`.env` (Compose le lit automatiquement).

```bash
git clone https://github.com/yahyaLago/projet-deploiement-.git
cd projet-deploiement-
# pour le projet seul, depuis la racine du depot :
cd Projet
docker compose up --build
```

Sur un clone propre, `models/model.joblib` et `data/raw/ai4i2020.csv` n'existent
pas (fichiers hors Git). Le service **`prepare`** s'en charge avant l'API : il
télécharge AI4I 2020 (empreinte SHA-256 vérifiée), retombe sur le jeu
synthétique si le réseau manque, puis entraîne le modèle dans `./models`. Les
services démarrent ensuite dans l'ordre : `prepare` → `api` (healthcheck) →
`ui` et `web`.

| Service | Image | Adresse |
|---|---|---|
| `api` | `ghcr.io/yahyalago/predimaint:v1.0.1` (ou build local) | <http://localhost:8000/docs> |
| `ui` (console Streamlit) | `ghcr.io/yahyalago/predimaint-ui:v1.0.1` (ou build local) | <http://localhost:8501> |
| `web` (poste de quart) | `python:3.12-slim` + `web/` monté | <http://localhost:5500> |
| `prepare` | même image que `api` | tâche unique, puis s'arrête |

Pour utiliser les images **publiées** (tag `v1.0.1`, sans reconstruire) :

```bash
docker compose pull
docker compose up
```

L'API et l'interface ont chacune leur image : l'API n'embarque ni Streamlit,
ni MLflow, ni les tests, mais elle embarque les fiches `docs/fiches/` pour
l'assistant ; l'interface n'embarque pas scikit-learn. Le compose monte
`models/` en lecture seule pour l'API (lecture-écriture pour `prepare`) et
`index/` + `logs/` en écriture pour que la réindexation et la dérive survivent
aux redémarrages. Ollama tourne sur l'hôte et est joignable depuis le
conteneur via `host.docker.internal:11434` (optionnel : sans lui, l'API reste
en TF-IDF extractif).

**Adresse de démonstration.** Aucun serveur public n'est hébergé pour ce rendu :
la démonstration tourne sur la machine du groupe avec `docker compose up`, ou
avec `uvicorn` + `streamlit` (démarrage rapide ci-dessus), aux adresses
suivantes : API <http://localhost:8000/docs>, UI <http://localhost:8501>,
client web <http://localhost:5500>. La clé de démonstration est fournie à part
(dans `.env`, jamais dans le rapport). Pour une démonstration sur une machine
propre ou un serveur de test : cloner le dépôt (ou le tag `v1.0.1`), lancer
`docker compose up --build` (ou `docker compose pull && docker compose up`),
puis exposer les ports 8000, 8501 et 5500.

## Choix assumés

- **Seuil appris par validation croisée**, jamais sur le jeu de test : un seuil
  choisi sur le test serait une fuite déguisée.
- **Probabilités calibrées (Platt par défaut)** : le calibrateur est appris
  sur les probabilités hors pli du jeu d'entraînement, jamais sur le test ;
  le seuil (0,27) est ensuite choisi sur les probabilités calibrées. Score de
  Brier 0,0082 contre 0,0088 brut ; l'isotone (Brier 0,0074) est disponible
  avec `--calibration isotonic` mais fait tomber le rappel à 0,838 sous le
  critère 0,85. Les anciens bundles sans calibrateur restent lisibles
  (`calibration = none`).
- **Un seul artefact** `models/model.joblib` : modèle, seuil, variables,
  métriques et statistiques de référence (moyenne/écart-type pour la dérive)
  dans le même fichier.
- **Facteurs contributifs heuristiques** : dans `/predict`, `top_factors` reste
  une approximation (importance × écart standardisé), documentée comme telle ;
  pour une explication sérieuse, `/explain` fournit l'importance globale de la
  forêt et l'effet local par retrait à la moyenne (`residual` annoncé, car la
  forêt n'est pas additive).
- **Seuil 0,27 justifié par le coût** (TP10) : 10 000 DH par panne ratée,
  1 500 DH par fausse alerte ; seuil théorique 0,130, minimum de coût de
  validation 0,37 mais rappel 0,845 < 0,85. Le seuil 0,27 garde le critère
  rappel 0,85 sur le test et coûte 115 000 DH pour 2 000 cycles (ADR 009).
- **`n_jobs=1` au service** : la forêt est entraînée en parallèle, mais le
  scoring d'une ligne est plus rapide sans pool de threads (latence divisée
  environ par deux).
- **Assistant hybride, hors ligne par défaut** : TF-IDF extractif toujours
  disponible ; embeddings et LLM local seulement en bonus, avec repli
  automatique sur l'extrait si Ollama manque ou échoue. Le LLM ne répond qu'à
  partir des passages fournis et ses citations sont vérifiées ; aucune donnée
  ne sort du poste.
- **Clés par utilisateur, rôles et quota** : en plus des deux clés
  historiques, `PREDIMAINT_API_KEYS` (`nom:role:cle,...`) identifie chaque
  personne ; les clés sont comparées en temps constant avec
  `secrets.compare_digest`. Chaque utilisateur a son propre quota en mémoire
  (`PREDIMAINT_RATE_LIMIT`, 60 req/min par défaut, 0 pour désactiver) -> 429
  avec `Retry-After`. Fiche tarifaire réservée admin, filtre d'injection. Pas
  de TLS ni d'annuaire de comptes : pour plusieurs workers, il faudrait un
  limiteur partagé (Redis / reverse proxy).
- **L'API démarre sans modèle ni Ollama** : `/health` reste observable,
  `/predict` répond 503 avec la commande à lancer, l'assistant retombe en
  TF-IDF.
- **Données hors Git, chaîne versionnée par DVC** : `dvc repro` rejoue
  téléchargement vérifié puis entraînement ; le remote `stockage` est un
  bucket S3 sur MinIO local (`docker-compose.storage.yml`), identifiants dans
  `.dvc/config.local` (ignoré par Git), et la CI utilise un remote local dédié
  au runner.

## Suite

- [x] Mesurer sur le vrai AI4I et comparer aux critères d'acceptation
- [x] API, interface et `docker compose` validés en local
- [x] Versionner les données avec DVC
- [x] CI : exécuter aussi le test de charge p95 < 150 ms
- [x] Assistant RAG (bonus) sur les fiches de maintenance
- [x] Intégrer les acquis TP1–TP9 : rôles, CORS + client web, index sémantique,
      LLM local validé, extraction d'incident, refus sourcé, monitoring, dérive,
      évaluation hit@3, filtre d'injection, ADR
- [x] Calibrer les probabilités (Platt / isotone) pour afficher un vrai risque
- [x] Configurer un stockage DVC distant (S3 MinIO local) et rejouer `dvc repro` en CI
- [x] Ajouter un rate limiting et des clés par utilisateur (au-delà du rôle)
- [x] TP10 : expliquer les alertes (`POST /explain`), mesurer par le coût
      (ADR 009, seuil 0,27 confirmé), fiche du modèle, tests de comportement
      et version 1.0.0

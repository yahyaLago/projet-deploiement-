# Support de présentation - PrediMaint

Projet du module *Développement et déploiement d'applications intelligentes*
(S2) : prédire la probabilité de panne d'une machine à partir de ses capteurs
et aider le responsable de maintenance à décider d'un arrêt préventif.

La version projetable est le diaporama [`presentation/index.html`](../presentation/index.html)
(18 diapositives, thème atelier, captures réelles, notes orateur avec la touche `N`) ;
son export PDF 16:9 est [`presentation/PrediMaint-presentation.pdf`](../presentation/PrediMaint-presentation.pdf).

Ce document prépare la **présentation orale** (contenu des diapositives et
notes de l'orateur). Il complète [`soutenance.md`](soutenance.md), qui donne le
scénario minuté de démonstration et la liste des questions probables, et
[`integration-des-tp.md`](integration-des-tp.md), qui relie chaque TP à sa
brique. Les chiffres viennent de `reports/metrics.json`, `reports/rag_metrics_*.json`
et des mesures faites sur le poste du groupe (dates citées quand elles comptent).

**Mode d'emploi.** Chaque section correspond à une diapositive (ou un groupe
de deux diapositives). Le bloc « À dire » est le texte que l'orateur peut
suivre ; le bloc « Si on demande » donne la réponse courte et le fichier où
prouver. Durée totale visée : **10 à 12 minutes de présentation**, suivies des
8 minutes de démonstration prévues par le professeur (voir
[`soutenance.md`](soutenance.md)).

## Sommaire des diapositives

| # | Diapositive | Idée à retenir |
|---|---|---|
| 1 | PrediMaint en une phrase | 6 capteurs → 1 probabilité → une décision humaine |
| 2 | Méthodologie et rubriques | 12 séances intégrées, décisions tracées, 214 tests |
| 3 | Problèmes → technologies | chaque technologie répond à un problème précis |
| 4 | Les données | AI4I 2020, 10 000 cycles, 3,4 % de pannes, features choisies |
| 5 | Le modèle | forêt aléatoire calibrée, F2 0,853, seuil 0,27 |
| 6 | MLflow et DVC | chaque run est relié aux données exactes |
| 7 | Architecture | deux interfaces, une API, des données persistantes |
| 8 | Inconvénients et limites | ce que le système ne fait pas |
| 9 | Frontend documenté | poste de quart public, console opérationnelle |
| 10 | Backend documenté | routes, rôles, codes d'erreur |
| 11 | Docker : services et machine propre | `prepare` → `api` → `ui` + `web`, images v1.0.1 |
| 12 | Explicabilité | pourquoi cette valeur ? |
| 13 | Monitoring | latence, `/stats`, journal des prédictions |
| 14 | Dérive | méthode des écarts-types et conséquences |
| 15 | Scénarios et conséquences | 6 relevés, 6 décisions, aucune automatique |
| 16 | Assistant RAG (optionnel) | sourcé, refus explicite, hors ligne possible |
| 17 | Règles métier vs ML | qui décide quoi |
| 18 | Bilan et suite | livré, tagué, testé, perfectible |

---

## Diapositive 1 - PrediMaint en une phrase

**Contenu affiché**

- PrediMaint : prédiction de panne d'une machine à partir de ses capteurs.
- Entrées : température de l'air, température du processus, vitesse de
  rotation, couple, usure de l'outil, type de produit (L / M / H).
- Sortie : probabilité de panne du cycle, niveau d'alerte (faible, modéré,
  élevé), mode probable (TWF, HDF, PWF, OSF), facteurs qui pèsent.
- **Aide à la décision** : le système n'arrête jamais la machine seul.
- Groupe **Yahya BAID, Ahmed RAOUI, Wenn BOUKA, Mazine CHATER** ; version
  **1.0.0** ; 214 tests hors ligne ; images Docker publiées (`v1.0.1`).

**À dire**

> « Une panne coûte 10 000 DH, une fausse alerte 1 500 DH. PrediMaint transforme
> six mesures d'un cycle machine en une probabilité de panne calibrée, avec un
> seuil choisi pour le coût, une explication des facteurs et un assistant qui
> cite les fiches de maintenance. C'est un outil d'aide : c'est le responsable
> qui décide de l'arrêt. »

**Si on demande** : « Pourquoi pas un arrêt automatique ? » → la fiche du
modèle annonce les limites (rappel 0,853 : 10 pannes ratées sur 68 ; règles
RNF imprévisibles) et un arrêt automatique coûterait plus qu'il ne rapporte.
Voir `docs/model_card.md`.

---

## Diapositive 2 - Méthodologie et rubriques

**Contenu affiché**

- Un **fil rouge** : le sujet n° 1 (panne d'une machine) traverse les 12
  séances ; chaque TP a laissé une brique branchée sur l'API (`docs/integration-des-tp.md`).
- **Rubriques du dossier** :
  1. étude de conception (`docs/etude-de-conception.md`, sections 0 à 11) ;
  2. guide simple (`docs/comprendre-le-projet.md`, `docs/histoire-workflow.md`) ;
  3. synthèse TP1 à TP10 (`docs/integration-des-tp.md`) ;
  4. décisions d'architecture (`docs/adr/001-...` à `docs/adr/009-...`) ;
  5. fiche du modèle (`docs/model_card.md`) et fiche tarifaire protégée ;
  6. code commenté en français (`src/predimaint/`, `ui/`, `web/`).
- **Méthode de travail** :
  - partir d'un besoin et écrire la décision (ADR) avant de coder ;
  - un test hors ligne par comportement (`tests/`, 214 tests) ;
  - une chaîne CI qui rejoue tout (ruff, pytest, wheel, DVC, Docker, charge) ;
  - ne jamais committer données, modèles, secrets, caches ;
  - versionner les livraisons (tags `v1.0`, `v1.0.0`, `v1.0.1`).

**À dire**

> « On n'a pas construit dix exercices séparés : on a pris le sujet comme un
> produit et chaque séance a ajouté une brique. Les choix sont écrits dans des
> ADR, les comportements dans des tests, et la CI vérifie qu'on n'a rien cassé.
> Résultat : 214 tests passent hors ligne, sans Ollama, sans le vrai CSV. »

**Si on demande** : « Comment avez-vous réparti le travail ? » → chaque
membre connaît tout le module ; la répartition fine suit les livrables
individuels (TP10 dans `Livrables/Mazine_CHATER/TP10/`, branche
`mazine-chater`). Ne pas inventer de pourcentages.

---

## Diapositive 3 - Problèmes → technologies

**Contenu affiché (tableau)**

| Problème concret | Technologie retenue | Pourquoi celle-là |
|---|---|---|
| Servir une prédiction à une application | **FastAPI + Pydantic** | API HTTP typée, validation automatique, `/docs` OpenAPI lisible |
| Apprendre sur des données tabulaires | **scikit-learn** (Random Forest) | robuste, gère les non-linéarités, importance des variables, pas de GPU |
| Probabilités utilisables comme risque | **calibration Platt** | les probabilités brutes de la forêt sont trop tranchées ; Brier 0,0088 → 0,0082 |
| Choisir le seuil d'alerte | **coût des erreurs** (TP10) | 10 000 DH par panne ratée, 1 500 DH par fausse alerte ; ADR 009 |
| Refabriquer données et modèle | **DVC** (+ script SHA-256) | `dvc repro` rejoue `download` → `train`, `dvc.lock` fige les empreintes |
| Retrouver un entraînement | **MLflow** (SQLite local) | params, métriques, modèle et empreinte des données dans un même run |
| Deux interfaces sans dupliquer la logique | **Streamlit** (console) + **HTML/JS statique** (poste de quart) | même API, un seul score, un seul assistant ; le web tient dans un fichier |
| Déployer sur une machine propre | **Docker + Compose** | images séparées API / UI, healthcheck, volumes, service `prepare` |
| Protéger l'accès et les coûts | **clés `X-API-Key`, rôles, quota** | comparaison en temps constant, 401/403, 429 + `Retry-After` |
| Répondre sur les fiches maintenance | **TF-IDF** + index sémantique **Ollama** + **LLM local** optionnels | marche hors ligne ; le LLM ajoute la rédaction, jamais l'invention |
| Surveiller et détecter une dérive | **middleware + `/stats` + `/drift`** | journal des requêtes, `logs/predictions.jsonl`, écart en écarts-types |
| Garantir la non-régression | **pytest + ruff + GitHub Actions** | 214 tests hors ligne, build Docker, test de charge, publication ghcr |

**À dire**

> « Chaque ligne du tableau est un problème qu'on a rencontré, pas une mode.
> Par exemple, DVC existe parce que le modèle et le CSV ne sont pas dans Git :
> on veut pouvoir dire avec quelles données exactes le modèle a été produit. »

**Si on demande** : « Pourquoi pas Kubernetes / un vrai cluster ? » → le
périmètre est un poste d'atelier et une démonstration : Compose décrit quatre
services et l'image est prête à être déployée sur un orchestrateur si besoin.
Kubernetes ajouterait un coût d'exploitation sans bénéfice ici (voir
diapositive 8).

---

## Diapositive 4 - Les données (pourquoi / traitement)

**Contenu affiché**

- **Jeu AI4I 2020** (UCI, CC BY 4.0) : 10 000 cycles, 14 colonnes,
  **339 pannes (3,39 %)**, 5 modes : TWF 46, HDF 115, PWF 95, OSF 98, RNF 19.
- **Pourquoi ce jeu** : c'est le jeu de référence du sujet (capteurs d'une
  machine réelle simulée) ; il contient les cinq mécanismes de panne et le
  type de produit ; il est de taille suffisante pour un test sérieux (68 pannes
  dans le test) et public, donc reproductible.
- **Traitement** :
  - téléchargement **vérifié par SHA-256** (`scripts/download_data.py`, archive
    UCI `f601f142…` ou CSV direct `dc6630cd…`) ; jamais commité ;
  - **nettoyage** : aucune valeur manquante ; colonnes inutiles à la prédiction
    écartées (identifiants, indicateurs de mode qui sont des fuites de la
    réponse) ;
  - **variables** (10) : 5 capteurs bruts + type encodé en 2 indicatrices
    (`type_M`, `type_H`, référence `L`) + 3 variables dérivées :
    `temp_diff_k` = process − air, `power_w` = couple × vitesse × 2π / 60,
    `wear_torque` = usure × couple ;
  - **découpage stratifié 80 / 20** (graine 42) : 8 000 cycles d'entraînement
    (271 pannes) et 2 000 de test (68 pannes) ; le test ne sert **jamais** à
    choisir le seuil ni le calibrateur ;
  - versionné par **DVC** (`dvc.yaml`, `dvc.lock`), empreinte SHA-256 du
    tableau dans le bundle et dans MLflow.

**À dire**

> « Le jeu est très déséquilibré : 3,4 % de pannes. C'est pour ça que
> l'exactitude est trompeuse : un modèle qui dit toujours "pas de panne" a
> déjà 96,6 % d'exactitude. On a donc ajouté des variables physiques utiles
> (écart thermique, puissance, usure × couple) et on juge le modèle sur le
> rappel, le F2 et le coût. »

**Si on demande** : « Pourquoi ne pas utiliser les colonnes TWF, HDF, etc. ? »
→ ce sont les étiquettes du mode de panne, connues seulement après la panne :
les utiliser serait une fuite de la réponse. Le mode probable est calculé
après coup par des règles physiques (`predict.py:mode_probable`).

---

## Diapositive 5 - Le modèle (pourquoi / métriques / pourquoi ce seuil)

**Contenu affiché**

- **Modèle** : `RandomForestClassifier` (300 arbres, `min_samples_leaf=2`,
  `class_weight="balanced_subsample"`), suivi d'une **calibration Platt**
  apprise sur les probabilités hors pli de l'entraînement.
- **Pourquoi une forêt aléatoire** : données tabulaires de petite taille,
  relations non linéaires et interactions (usure × couple), peu de réglages,
  importance des variables, entraînement en secondes sur CPU, pas de GPU.
- **Pourquoi pas la régression logistique seule** : baseline mesurée, rappel
  0,603 et F2 0,499, très loin de la forêt (F2 0,853) ; elle reste dans les
  tests comme témoin.
- **Métriques au seuil 0,27 (test, 2 000 cycles)** :

| Métrique | Valeur | Lecture |
|---|---|---|
| Rappel | **0,853** | 58 pannes détectées sur 68 ; critère ≥ 0,85 |
| Précision | 0,853 | 58 vraies alertes sur 68 |
| F2 | **0,853** | critère ≥ 0,80 ; gain +0,354 sur la baseline |
| PR-AUC | 0,869 | qualité du classement, indépendante du seuil |
| ROC-AUC | 0,971 | séparation globale |
| Brier | 0,00818 | calibration des probabilités (0,00881 brut) |
| Fausses alertes | 0,52 % | 10 faux positifs sur 1 932 cycles sains |
| Matrice | TP 58, FP 10, FN 10, TN 1 922 | |

- **Pourquoi le seuil 0,27** (ADR 009) :
  - coût des erreurs : FN = 10 000 DH, FP = 1 500 DH ; coût total
    = `10 × 10 000 + 10 × 1 500 = 115 000 DH` pour 2 000 cycles ;
  - seuil **théorique** = `1 500 / (10 000 + 1 500) = 0,130` ;
  - sur validation croisée, le seuil F2 est 0,27 (rappel 0,849) ; le minimum
    de coût est 0,37 (rappel 0,845) mais casse le critère rappel ≥ 0,85 ;
  - sur le test, 0,31 coûte 110 500 DH (−4 500 DH, soit 3,9 %), mais le
    choisir sur le test serait un surajustement ;
  - **0,27 est conservé** : il tient les critères et reste proche du minimum.
- **Calibration** : isotone descend le Brier à 0,00739 mais fait tomber le
  rappel à 0,838, sous le critère ; Platt est retenue par défaut.

**À dire**

> « On ne choisit pas le seuil sur le F1 ni sur le test. On le choisit sur la
> validation croisée avec le coût des erreurs, puis on le vérifie sur le test.
> Le seuil théorique 0,130 vient des coûts ; on retient 0,27 parce que 0,37
> ferait passer le rappel sous 85 %, ce que le cahier des charges refuse. »

**Si on demande** : « Le rappel plafonne à 0,853, pourquoi ? » → sur 68 pannes
du test, 10 échappent au modèle, notamment des RNF et des cas limites ; le
dire avant qu'on le demande (`docs/model_card.md`, limites).

---

## Diapositive 6 - MLflow et DVC (traçabilité)

**Contenu affiché**

- **Ce que MLflow journalise** (`train.py:_log_mlflow`) :
  - expérience `predimaint`, run `rf-1.0.0`, stockage `sqlite:///mlflow.db`
    (surchargeable par `PREDIMAINT_MLFLOW_URI`) ;
  - paramètres : `modele`, `n_estimators`, `min_samples_leaf`,
    `max_features`, `class_weight`, `seuil`, `version`, `calibration`,
    `data_sha256` ;
  - métriques : `test_*` (toutes les métriques du bundle) et
    `baseline_logistique_*` ;
  - modèle : artefact `model` avec signature, exemple d'entrée et types
    autorisés, rechargeable par `mlflow.sklearn.load_model("runs:/<id>/model")`
    (vérifié à la main sur MLflow 3.18, ~24 s) ;
  - lecture : `mlflow ui --backend-store-uri sqlite:///mlflow.db`.
- **Ce que DVC apporte en plus** :
  - `dvc repro` rejoue `download` → `train` si le code, les
    paramètres (`params.yaml`) ou les données changent ;
  - `dvc.lock` (suivi dans Git) fige les empreintes des entrées et sorties ;
  - `dvc metrics show` relit `reports/metrics.json` ;
  - stockage distant S3 local (MinIO, `docker-compose.storage.yml`) pour
    `dvc push` / `dvc pull` ; la CI (`pipeline-dvc`) rejoue la chaîne et pousse
    puis restaure depuis un stockage local au runner.
- **Pourquoi les deux** : DVC versionne les **données et le pipeline**, MLflow
  garde le **détail de chaque entraînement** (et permet de comparer des runs).
  L'empreinte SHA-256 des données fait le lien entre les deux mondes.

**À dire**

> « Le modèle et le CSV ne sont pas dans Git. DVC dit comment les
> reconstruire, MLflow dit ce qui s'est passé pendant l'entraînement. Le bundle
> `model.joblib` contient aussi l'empreinte des données et le seuil, pour
> qu'une prédiction sache avec quel modèle elle a été produite. »

**Si on demande** : « Où est le MLflow en production ? » → MLflow n'est pas
un service de l'API : c'est un outil d'entraînement (`mlflow.db` et
`mlruns/` restent locaux, non commités). L'API expose `GET /model` pour la
version et les métriques du bundle chargé.

---

## Diapositive 7 - Architecture (et inconvénients)

**Contenu affiché (schéma)**

```text
  Poste de quart (web statique)      Console Streamlit (4 onglets)
  http://localhost:5500              http://localhost:8501
  fetch + X-API-Key                  client Python httpx + X-API-Key
                    \                      /
                     v                    v
              +------------------------------------+
              |  API FastAPI  (port 8000)          |
              |  clés, rôles, quota, validation    |
              |  /predict /explain /assistant      |
              |  /incident /stats /drift /health   |
              +------------------------------------+
                 |            |             |
                 v            v             v
        models/model.joblib  logs/         index/
        (bundle + seuil)     predictions   embeddings
                 ^            ^             ^
        prepare ( télécharge, entraîne si absent )

  Ollama (hôte : host.docker.internal:11434) : optionnel
  MLflow / DVC : outillage d'entraînement, hors service
```

- **Deux interfaces, un même moteur** : le poste de quart est la page
  d'accueil publique (hero, parcours Relever → Comparer → Décider, exemples,
  comparateur en direct, cinq mécanismes, assistant) ; la console est le poste
  opérationnel (Prédiction, Incident, Données, Supervision). Aucune logique de
  score n'est dupliquée : tout passe par l'API.
- **Persistance** : `models/` en lecture seule pour l'API (lecture-écriture
  pour `prepare`), `data/raw/` en lecture seule, `index/` et `logs/` en
  écriture pour survivre aux redémarrages.
- **Inconvénients et limites assumés** :
  - **pas de TLS ni d'annuaire de comptes** : clés en variables
    d'environnement, comparaison en temps constant, mais pas de rotation ni de
    révocation centralisée ;
  - **quota en mémoire, par processus** : remis à zéro au redémarrage ; pour
    plusieurs workers, prévoir Redis ou un reverse proxy ;
  - **un seul worker API**, un seul poste : suffisant pour l'atelier et la
    démo, pas pour une usine entière ;
  - **pas de Kubernetes** : Compose suffit pour quatre services ; l'image est
    prête pour un orchestrateur si le besoin vient ;
  - **Ollama lourd sur CPU** (6 à 9 s) et optionnel : l'API reste utilisable
    sans lui (TF-IDF extractif, `/incident` en 503) ;
  - **stockage local** : `logs/` et `index/` sont des fichiers locaux, pas une
    base ; le stockage DVC MinIO est local au poste (pour partager, exposer
    S3) ;
  - **pas de serveur public hébergé** : la démo tourne sur la machine du
    groupe (`docker compose up`).

**À dire**

> « L'architecture tient en trois couches : interfaces, API, fichiers
> persistants. Ce qui est volontairement simple : quatre services Docker, des
> fichiers pour les journaux et l'index, pas de base de données. Les limites
> sont écrites : sans TLS, le quota vit en mémoire, et un seul worker. »

**Si on demande** : « Comment l'API tient-elle la charge ? » → test de charge
`scripts/load_test.py` : 100 requêtes séquentielles, 100 % HTTP 200, p95
66,8 ms pour un critère de 150 ms ; la CI rejoue ce test.

---

## Diapositive 8 - Inconvénients et limites (détail)

**Contenu affiché**

- **Qualité** : rappel 0,853 (10 pannes manquées sur 68) ; le modèle ne
  rattrape pas les RNF ni tous les cas limites ; coûts 10 000 / 1 500 DH =
  hypothèses à valider avec le chef d'atelier.
- **Explicabilité** : les contributions locales décrivent ce que le modèle a
  appris, **pas** une causalité physique ; `/explain` indique
  `additive=false`.
- **Dérive** : méthode simple (moyenne des derniers relevés comparée aux
  statistiques d'entraînement), pas de détection multivariée ni de dérive de
  la performance (on n'a pas la vérité terrain en ligne).
- **Sécurité** : pas de TLS, clés en environnement, pas de comptes ; la fiche
  tarifaire est protégée par rôle, pas par chiffrement.
- **Assistant** : dépend d'Ollama pour la rédaction et l'index sémantique ;
  sans lui, recherche TF-IDF et extrait brut. L'index sémantique n'est pas
  versionné (reconstructible par `python -m predimaint.rag_index` ou bouton
  admin).
- **Déploiement** : pas de reverse proxy ni de HTTPS dans le Compose ;
  `web` est servi par `python -m http.server` (démonstration, pas production).
- **Ce qui est hors périmètre, dit clairement** : pas de TLS ni d'annuaire,
  pas de Redis, pas de multi-workers, pas de cluster Kubernetes, pas
  d'exercice TP8 « deux PC » (un seul poste disponible ; protocole décrit).

**À dire**

> « On préfère annoncer les limites nous-mêmes : c'est plus crédible, et
> c'est écrit dans la fiche du modèle et l'étude de conception. Les coûts
> 10 000 / 1 500 DH sont des hypothèses d'atelier ; si le chef les change, on
> relance `python -m predimaint.evaluation` et le seuil se recalcule. »

---

## Diapositive 9 - Frontend documenté

**Contenu affiché**

| | Poste de quart (`web/index.html`) | Console de maintenance (`ui/app.py`) |
|---|---|---|
| Rôle | **Page d'accueil publique** : vitrine et découverte | **Poste de travail opérationnel** après connexion |
| Techno | 1 fichier HTML/CSS/JS, `fetch`, CORS | Streamlit 1.67, client Python `PrediMaintClient` (httpx) |
| Connexion | boutons de démo (technicien / admin) + clé, `GET /me` | barre latérale : clé + boutons de démo + déconnexion, `GET /me` |
| Contenu | hero + bandeau vivant (`/health`, `/stats` toutes les 15 s), 3 étapes **Relever → Comparer → Décider**, 5 scénarios, comparateur en direct (TWF, HDF, PWF, OSF), 5 mécanismes de panne, assistant | écran de connexion, bandeau compact (seuil + état API), 4 onglets : **Prédiction** (score, facteurs, `/explain`, comparateur après calcul), **Incident**, **Données**, **Supervision** |
| Rôles | technicien : prédire + assistant public ; admin : + tarifs et réindexation | idem ; la réindexation n'apparaît que pour l'admin |
| Anti-redondance | porte le parcours public et les mécanismes | ne répète ni hero marketing, ni 3 étapes, ni 5 mécanismes, ni clés en double |

- **Thème commun** « atelier / carnet de maintenance » : papier, encre marine,
  orange sécurité ; titres centrés ; symboles non-emoji (● ◆ ▲ ▸ ▾ › × ·) et
  SVG inline ; aucune police externe.
- **Erreurs lisibles** : `_formater_detail` (client Python) et
  `formaterDetail` (JS) traduisent les 422 Pydantic en phrases françaises.
- **Vulgarisation** : le langage courant est affiché, les détails techniques
  sont repliés dans des encarts « Détails techniques » (`<details>`).

**À dire**

> « Les deux interfaces se ressemblent parce qu'elles partagent le même thème,
> mais elles n'ont pas le même rôle. Le poste de quart est la page d'accueil
> qu'on montre à l'atelier : il explique, compare en direct et interroge les
> fiches. La console va droit au poste : prédire, expliquer, superviser. »

**Si on demande** : « Pourquoi deux interfaces ? » → le client web répond au
TP2 (fetch + CORS, léger, sans installation) et sert d'accueil ; Streamlit
répond au TP3 et porte les outils complets (incident, données, supervision).
Les deux appellent la même API (`config.py`, `client.py`).

---

## Diapositive 10 - Backend documenté

**Contenu affiché**

| Route | Méthode | Rôle requis | Ce qu'elle fait |
|---|---|---|---|
| `/` | GET | public | nom, version, liens |
| `/health` | GET | public | état, modèle chargé ou non, version |
| `/me` | GET | clé valide | `{nom, role}` ; 401 si clé absente ou fausse |
| `/model` | GET | public | version, seuil, métriques, date, variables |
| `/dataset/summary` | GET | public | aperçu AI4I pour l'onglet Données |
| `/predict` | POST | clé | `SensorReading` → probabilité, alerte, mode probable, facteurs |
| `/explain` | POST | clé | importance globale + contributions locales (`additive=false`) |
| `/assistant` | POST | clé | réponse sourcée ou `PAS_TROUVE` ; tarifs réservés admin |
| `/assistant/reindex` | POST | **admin** | reconstruit l'index sémantique ; 403 technicien |
| `/incident` | POST | clé | message libre → formulaire `Incident` validé (LLM local) ; 503 sans LLM |
| `/stats` | GET | public | compteurs, latences, codes HTTP, 429 |
| `/drift` | GET | public | dérive des entrées (`last` optionnel) |

- **Validation** : `SensorReading` avec `extra="forbid"` et plages physiques
  (air 250–350 K, process 250–400 K, vitesse 0–10 000 tr/min, couple
  0–500 N·m, usure 0–10 000 min) ; 422 explicite.
- **Rôles** : `technician321` / `admin321` en démo (variables
  `PREDIMAINT_API_KEY`, `PREDIMAINT_ADMIN_KEY`), clés par utilisateur
  `PREDIMAINT_API_KEYS` (`nom:role:cle,...`), quota 60 req/min par défaut
  (`PREDIMAINT_RATE_LIMIT`), 429 + `Retry-After`.
- **CORS** : limité à `http://localhost:5500` et `127.0.0.1:5500` par défaut.
- **Journalisation** : middleware HTTP (une ligne par requête), journal des
  prédictions `logs/predictions.jsonl` (capteurs + sortie), alimente `/drift`.
- **Code** : `src/predimaint/api.py`, `schemas.py`, `security.py`,
  `ratelimit.py`, `monitoring.py`, `drift.py`, `client.py`.

**À dire**

> « L'API est le seul endroit où le score est calculé. Chaque route a un
> contrat typé, et les erreurs sont propres : 401 sans clé, 403 pour un
> technicien qui demande la réindexation, 422 pour un relevé hors plages, 503
> si le modèle ou le LLM manque. Tout est visible dans `/docs`. »

**Si on demande** : « Pourquoi `/stats` et `/health` sont-ils publics ? » →
ils ne contiennent ni donnée personnelle ni secret ; c'est le bandeau vivant
du poste de quart et la supervision. Les routes qui coûtent ou exposent
(predict, explain, assistant, incident, reindex) demandent une clé.

---

## Diapositive 11 - Docker : services et machine propre

**Contenu affiché**

| Service | Image | Rôle | Port |
|---|---|---|---|
| `prepare` | `ghcr.io/yahyalago/predimaint:v1.0.1` (ou build) | tâche unique : si `models/model.joblib` manque, télécharge AI4I (SHA-256), repli synthétique sans réseau, entraîne | — |
| `api` | `ghcr.io/yahyalago/predimaint:v1.0.1` (ou build) | FastAPI/uvicorn ; attend `prepare` ; healthcheck | 8000 |
| `ui` | `ghcr.io/yahyalago/predimaint-ui:v1.0.1` (ou build `Dockerfile.ui`) | console Streamlit ; attend `api` sain | 8501 |
| `web` | `python:3.12-slim` + `./web` monté | poste de quart statique (`http.server`) | 5500 |

- **Machine propre (clone neuf)** :
  ```bash
  git clone https://github.com/yahyaLago/projet-deploiement-.git
  cd projet-deploiement-/Projet
  docker compose up --build        # construit et lance prepare -> api -> ui + web
  # ou images publiées (sans reconstruire) :
  docker compose pull && docker compose up
  ```
- **Aucun `.env` obligatoire** : sans fichier, le compose prend les clés de
  démonstration (`technician321` / `admin321`) ; pour personnaliser, copier
  `.env.example` en `.env` (Compose le lit automatiquement).
- **Pourquoi `prepare`** : `models/model.joblib` et `data/raw/ai4i2020.csv`
  sont hors Git ; sans cette étape, `/predict` répondrait 503 sur un clone
  propre. `prepare` rend le clone **réellement clonable**.
- **Images séparées** : l'API n'embarque ni Streamlit, ni MLflow, ni les
  tests, mais embarque `docs/fiches/` pour l'assistant ; l'UI n'embarque pas
  scikit-learn. Publication par le workflow `Projet - CI` sur tag `v*`
  (`permissions: packages: write`), job `publier-image`.
- **Version publiée** : tags `v1.0` et `v1.0.0` = commit `57626a0` (ancienne
  interface) ; **`v1.0.1`** = interface actuelle (rôles, anti-redondance,
  service `prepare`). Les tags existants ne sont jamais déplacés.
- **Ollama** : service sur l'hôte, joignable via `host.docker.internal:11434`
  (`extra_hosts: host-gateway`) ; optionnel (`PREDIMAINT_LLM_ENABLED=0`).
- **DVC/MinIO** : service séparé (`docker-compose.storage.yml`), lancé
  seulement pour `dvc push` / `dvc pull`.

**À dire**

> « Pour qu'un PC propre puisse cloner et lancer, il fallait régler le cas du
> modèle absent : le service `prepare` s'en occupe avant l'API. Sur une machine
> avec réseau, il télécharge AI4I et vérifie l'empreinte ; sans réseau, il
> entraîne sur le jeu synthétique. Ensuite, `api`, `ui` et `web` démarrent
> dans l'ordre grâce aux `depends_on` et au healthcheck. »

**Si on demande** : « Pourquoi ne pas mettre le modèle dans l'image ? » → il
est versionné à part (DVC, hors Git) et volumineux : le monter en volume permet
de le remplacer sans reconstruire l'image, et `prepare` le génère au premier
lancement. Voir `Dockerfile`, `Dockerfile.ui`, `docker-compose.yml`,
`.dockerignore`.

---

## Diapositive 12 - Explicabilité : pourquoi cette valeur ?

**Contenu affiché**

- **Deux niveaux** :
  1. **globale** : importance des variables par impureté de la forêt
     (`importance_globale(model)`) — `rotational_speed_rpm` 0,201,
     `torque_nm` 0,191, `power_w` 0,185, `tool_wear_min` 0,134,
     `wear_torque` 0,121, `temp_diff_k` 0,089, air 0,047, process 0,026,
     type_M 0,006, type_H 0,002 ;
  2. **locale** (`POST /explain`) : pour un relevé, on calcule la probabilité
     de référence (`base_probability`, relevé moyen) puis l'**effet de chaque
     variable par retrait à la moyenne** ; on renvoie `contributions` en points
     de probabilité, `residual` et `additive: false`.
- **Exemple** (`L`, 300 / 302 K, 1 200 tr/min, 70 N·m, 240 min) :
  probabilité **0,8694** (alerte élevée, mode TWF) ;
  `wear_torque` +0,4017, `torque_nm` +0,3132, `rotational_speed_rpm` +0,1218,
  `tool_wear_min` +0,1041, `residual` −0,0624.
- **Lecture** : « l'outil est usé **et** le couple est élevé » pèse le plus ;
  c'est cohérent avec la règle OSF / le mode TWF, sans prétendre à une cause
  physique.
- **Autres repères** : `top_factors` de `/predict` (heuristique rapide pour
  l'interface) et `likely_mode` (règles constructeur, séparées du modèle).
- **Limites** : contributions correlées entre elles, `additive=false`
  signifie que la somme des contributions n'égale pas exactement l'écart à la
  base ; ce n'est pas du SHAP exact (la régression logistique en aurait un,
  pas la forêt).

**À dire**

> « Pour répondre à "pourquoi cette valeur ?", on donne d'abord les variables
> qui comptent en général, puis pour ce relevé précis l'effet de chaque
> variable. Ici, l'usure combinée au couple ajoute 0,40 point de probabilité :
> c'est le signal OSF/TWF. On précise toujours que c'est une explication du
> modèle, pas une cause physique. »

**Si on demande** : « Pourquoi `additive: false` ? » → la forêt est non
linéaire : les effets des variables interagissent (usure × couple). La somme
des contributions locales ne reconstruit donc pas exactement la probabilité ;
le champ `residual` donne l'écart. Voir `src/predimaint/explain.py` et
`docs/adr/009-seuil-par-le-cout.md`.

---

## Diapositive 13 - Monitoring : latence et santé

**Contenu affiché**

- **Ce qui est mesuré** :
  - middleware HTTP : une ligne de journal par requête (méthode, chemin,
    code, durée en ms) ;
  - `GET /stats` : nombre de requêtes, erreurs 5xx, latences (moyenne, p95),
    répartition par code HTTP, compteur de 429 ; compteurs **en mémoire**
    depuis le démarrage ;
  - `logs/predictions.jsonl` : une ligne par prédiction (capteurs + sortie),
    relu par `/drift` ;
  - `GET /health` : état du service et `model_loaded` (l'API démarre sans
    modèle, `/predict` renvoie alors 503 avec la commande à lancer).
- **Latences mesurées** :
  - `/predict` : **p95 = 66,8 ms** pour 100 requêtes séquentielles (critère
    < 150 ms ; test `scripts/load_test.py` en CI avec quota désactivé) ;
  - force `n_jobs=1` dans `Predictor` : sur une ligne, le pool de threads
    coûte plus cher que le calcul (~88 ms contre ~46 ms par requête) ;
  - LLM local `qwen2.5:1.5b` (CPU, optionnel) : rédaction d'une réponse
    6,0–6,2 s, extraction d'incident 8,7 s, timeout 300 s.
- **Bandeau vivant du poste de quart** : `/health` + `/stats` toutes les 15 s,
  heure chaque seconde.
- **Ce que le monitoring ne fait pas** : pas de Prometheus/Grafana, pas
  d'alerte automatique sur seuil de latence ; les compteurs repartent à zéro
  au redémarrage (pas de base de métriques).

**À dire**

> « Le monitoring répond à deux questions : est-ce que l'API répond, et est-ce
> que les requêtes se passent bien ? On a un journal par requête, des
> compteurs dans `/stats`, et un journal des prédictions qui sert à la dérive.
> Le test de charge plafonne à 67 ms au 95e centile, bien sous les 150 ms
> demandés. »

**Si on demande** : « Comment savez-vous que le modèle se dégrade ? » → deux
signaux : la dérive des entrées (`/drift`, diapositive suivante) et les
compteurs d'erreurs/latences ; la performance réelle demanderait une vérité
terrain après coup, hors périmètre en ligne.

---

## Diapositive 14 - Dérive : méthode et conséquences

**Contenu affiché**

- **Principe** (`src/predimaint/drift.py`) : les relevés reçus
  (`logs/predictions.jsonl`, enrichis des variables dérivées) sont comparés
  aux statistiques d'entraînement rangées dans le bundle (`reference` :
  moyenne et écart-type par variable).
- **Méthode** :
  - pour chaque variable, écart des moyennes en écarts-types d'entraînement :
    `mean_shift = |moyenne_reçue − moyenne_ref| / écart_type_ref` ;
  - fenêtre par défaut : tous les relevés, ou `--last N` / `?last=N` ;
  - **minimum 30 relevés** (`MIN_RELEVES = 30`) : en dessous, pas de verdict ;
  - **limite 0,5 écart-type** (`LIMITE = 0.5`) : au-delà, la variable dérive ;
  - réponse : `drift` global, `n_releves`, détail par variable ; 503 si le
    modèle ou le journal manque ;
  - CLI : `python -m predimaint.drift --last 100`.
- **Pourquoi cette méthode** : simple, explicable, sans données de vérité
  terrain, elle détecte un capteur qui dérive ou une population qui change
  (par exemple des cycles plus usés). Elle est testée hors ligne
  (`tests/test_drift.py`).
- **Conséquences d'une dérive** :
  - vérifier les capteurs et la qualité des données ;
  - si elle est réelle et durable, **réentraîner** (`dvc repro` ou
    `python scripts/train.py`), comparer dans MLflow, publier un nouveau tag et
    reconstruire l'image ;
  - ne pas changer le seuil à la main sans repasser par `predimaint.evaluation`.
- **Limites** : détecte un décalage de moyenne, pas un changement de forme de
  distribution (variance, corrélation) ni une baisse de performance ; seuil
  0,5 et fenêtre 30 sont des choix de départ, à ajuster avec l'usage.

**À dire**

> « La dérive compare les derniers relevés aux statistiques d'entraînement :
> écart des moyennes en écarts-types, limite 0,5, minimum 30 relevés. C'est
> volontairement simple et lisible : si un capteur dérive, on le voit et on
> sait pourquoi. Ensuite, on vérifie les capteurs ; si la dérive est réelle, on
> réentraîne et on publie une nouvelle version. »

**Si on demande** : « Pourquoi 0,5 écart-type ? » → c'est un compromis entre
faux positifs (bruit normal) et sensibilité ; 30 relevés garantissent que la
moyenne n'est pas dominée par un cas isolé. Voir `drift.py` et
`docs/comprendre-le-projet.md`.

---

## Diapositive 15 - Scénarios et conséquences

**Contenu affiché (relevés réels au seuil 0,27)**

| Scénario | Relevé (`M`/`L`/`H`, air, process, tr/min, N·m, min) | Score | Alerte | Mode probable | Ce que le responsable fait |
|---|---|---|---|---|---|
| Cycle normal | M, 298,1 / 308,6 / 1 551 / 42,8 / 0 | 0,0000 | faible | — | rien, le cycle continue |
| Outil usé (TWF) | M, 300 / 311 / 1 300 / 65 / 230 | **0,9325** | élevée | TWF | changer l'outil avant la panne ; lire la fiche TWF |
| Dissipation (HDF) | M, 302 / 307 / 1 250 / 55 / 40 | **0,8151** | élevée | HDF | vérifier refroidissement et ventilation ; fiche HDF |
| Puissance hors plage (PWF) | H, 300 / 310 / 2 700 / 12 / 10 | **0,9755** | élevée | PWF | contrôler variateur, charge, mécanique ; fiche PWF |
| Surcharge (OSF) | M, 300 / 310 / 1 200 / 60 / 190 | **0,3212** | élevée | OSF | réduire la charge et vérifier l'outil ; fiche OSF |
| Machine usée (exemple `/explain`) | L, 300 / 302 / 1 200 / 70 / 240 | **0,8694** | élevée | TWF | intervention prioritaire ; explication : `wear_torque` +0,4017 |

- **Comment lire** :
  - alerte **faible** : probabilité < 0,135 (moitié du seuil) ;
  - alerte **modérée** : entre 0,135 et 0,27 ;
  - alerte **élevée** : ≥ 0,27 (le seuil de décision) ;
  - le **mode probable** est une règle physique, pas une sortie du modèle.
- **Conséquence dans le produit** : le technicien obtient le score, les
  facteurs, le mode probable ; l'interface propose la question et la fiche
  correspondantes ; **aucun arrêt automatique** n'est déclenché.
- **Ce que les scénarios montrent** : le score réagit aux motifs physiques
  (usure, écart thermique, puissance, surcharge) ; un relevé normal reste à 0 ;
  le cas OSF (0,3212) montre qu'un score juste au-dessus du seuil déclenche
  quand même l'alerte et une vérification.

**À dire**

> « Voilà les cinq exemples du poste de quart, plus le cas usé de
> l'explication. Le normal reste à zéro ; les quatre mécanismes montent
> nettement au-dessus de 0,27 ; le cas OSF est juste au-dessus du seuil, donc
> on alerte et on vérifie. Dans tous les cas, c'est le responsable qui décide :
> le système ne déclenche aucun arrêt. »

**Si on demande** : « Pourquoi le score TWF n'est-il pas à 1 ? » → le modèle
reste probabiliste et calibré ; la règle TWF dit seulement le mode probable.
Les valeurs affichées viennent du modèle réel `models/model.joblib` (version
1.0.0).

---

## Diapositive 16 - Assistant RAG (optionnel)

**Contenu affiché**

- **Pourquoi un RAG** : le score ne dit pas **quoi faire** ; les procédures,
  les couples de serrage, les modes de panne et les tarifs sont dans des
  fiches texte (`docs/fiches/`, 6 fiches dont `tarifs-pieces.md` réservée
  admin). Un RAG retrouve le bon passage et le cite, au lieu de laisser un LLM
  inventer.
- **Fonctionnement** :
  - découpage en morceaux de **150 mots / chevauchement 30** ; préfixe
    `document > section` pour l'index sémantique ;
  - recherche **TF-IDF** toujours disponible (hors ligne, aucune dépendance) ;
  - index **sémantique** Ollama `qwen3-embedding:0.6b` optionnel
    (`index/vecteurs.npy`, `index/morceaux.jsonl`), reconstruit par
    `python -m predimaint.rag_index` ou `POST /assistant/reindex` (admin) ;
  - seuil `SCORE_MIN = 0,35` ; sous le seuil ou sans source → **`PAS_TROUVE`**
    (refus explicite) ;
  - rédaction par LLM local `qwen2.5:1.5b` **optionnelle** ; les citations
    sont vérifiées avant d'être renvoyées ; un LLM absent laisse l'extrait
    TF-IDF.
- **Règles de sécurité** :
  - masque de rôle **avant** le classement : la fiche tarifs n'existe pas pour
    un technicien ; question tarifs → refus + message « cette fiche est
    réservée au rôle administrateur » ;
  - commentaires `<!-- acces: admin -->` retirés du texte indexé ; phrases
    d'injection retirées avant indexation ;
  - seule une clé admin peut réindexer (403 sinon).
- **Mesures** (17 questions de référence, `rag_eval/questions.jsonl`) :
  TF-IDF hit@3 **1,00** (hit@1 0,88) ; sémantique hit@3 **1,00** (hit@1 0,71) ;
  sans préfixe, hit@3 sémantique tombait à 0,94.
- **Ce qui est optionnel et pourquoi** : Ollama (LLM + embeddings) n'est pas
  nécessaire au cœur du service ; sans lui, prédiction, explication, coût,
  supervision et recherche TF-IDF restent disponibles. C'est un choix de
  déploiement (pas de dépendance à un service lourd) et de coût (CPU).

**À dire**

> « L'assistant ne répond qu'avec les fiches : il cite ses sources et refuse
> quand il ne sait pas. Les rôles sont appliqués avant la recherche, donc un
> technicien ne peut pas obtenir la fiche des tarifs, même si le LLM est
> bavard. Et tout marche sans Ollama : on retombe sur TF-IDF. »

**Si on demande** : « Que fait le LLM s'il invente une citation ? » → la
réponse est rejetée : les sources citées sont vérifiées contre les passages
fournis ; sinon refus. Voir `rag.py`, `corpus.py`, ADR 001 et
`tests/test_corpus.py`.

---

## Diapositive 17 - Règles métier vs ML

**Contenu affiché**

| Décision | Qui la prend | Où c'est écrit |
|---|---|---|
| Probabilité de panne du cycle | **modèle ML** (forêt + calibration Platt) | `train.py`, `predict.py` |
| Seuil d'alerte 0,27 | **règle de coût** validée par l'atelier (ADR 009) | `evaluation.py`, `docs/adr/009-seuil-par-le-cout.md` |
| Niveau d'alerte (faible / modéré / élevé) | règle : moitié du seuil, seuil | `predict.py` |
| Mode probable (TWF, HDF, PWF, OSF) | **règle physique** (seuils constructeur), pas le modèle | `predict.py:mode_probable` |
| RNF | reconnu comme imprévisible (~0,1 %) : aucune règle ne le détecte | fiche `rnf-panne-aleatoire.md` |
| Arrêt de la machine | **humain** (responsable de maintenance) | interface, fiche modèle |
| Accès aux tarifs | **rôle admin** (clé) | `security.py`, `corpus.py` |
| Réindexation de l'index sémantique | **rôle admin** | `api.py` `/assistant/reindex` |
| Refus d'une question hors corpus / trop faible | **seuil** `SCORE_MIN = 0,35` + règle `PAS_TROUVE` | `rag.py` |
| Détection de dérive | **règle statistique** : 0,5 écart-type, 30 relevés minimum | `drift.py` |

- **Trois familles** :
  1. **ML** : ce qui s'apprend des données (le risque) ;
  2. **règles métier / physiques** : ce qui vient du cahier des charges, des
     coûts ou des seuils constructeur (seuil, mode probable, rôles, refus,
     dérive) ;
  3. **décision humaine** : l'arrêt et l'action de maintenance.
- **Pourquoi cette séparation** : une règle métier est explicable et
  modifiable sans réentraîner ; le ML capte ce qu'aucune règle simple ne
  couvre. On ne demande pas au modèle de faire ce qu'une règle fait mieux.

**À dire**

> « Le modèle donne une probabilité ; il ne décide pas du mode de panne, il
> ne choisit pas le seuil, il ne donne pas accès aux tarifs et il n'arrête pas
> la machine. Chaque responsabilité est à sa place : le ML pour le risque, les
> règles pour le reste, l'humain pour la décision. »

**Si on demande** : « Le modèle pourrait-il apprendre le mode de panne ? » →
en théorie oui (classification multi-classes), mais les indicateurs TWF/HDF/
etc. sont des étiquettes connues après la panne ; les règles constructeur
suffisent pour orienter vers la fiche. On garde le modèle focalisé sur le
risque.

---

## Diapositive 18 - Bilan et suite

**Contenu affiché**

- **Livré** :
  - modèle calibré, seuil 0,27 justifié, F2/rappel 0,853, PR-AUC 0,869 ;
  - API FastAPI documentée, rôles, quota, `/explain`, `/drift`, `/stats` ;
  - deux interfaces (poste de quart public + console opérationnelle), thème
    atelier, sans redondance ;
  - assistant RAG sourcé, hors ligne en TF-IDF, Ollama optionnel ;
  - Docker : `prepare`, `api`, `ui`, `web` ; images ghcr publiées `v1.0.1` ;
  - DVC + MLflow, 214 tests hors ligne, ruff, CI (tests, DVC, Docker, charge,
    publication) ;
  - documentation : étude de conception, ADR 001 à 009, fiche du modèle,
    guide simple, synthèse TP, soutenance et ce support.
- **Tags** : `v1.0` (projet), `v1.0.0` (TP10), **`v1.0.1`** (interface
  actuelle + `prepare` + images à jour). La branche `mazine-chater` porte le
  TP10 S12 (dossier `Livrables/Mazine_CHATER/TP10/`).
- **Ce qu'on ferait ensuite** :
  - TLS et comptes (ou reverse proxy), quota partagé (Redis) pour plusieurs
    workers ;
  - dérive multivariée et suivi de performance avec vérité terrain ;
  - validation des coûts 10 000 / 1 500 DH avec l'atelier et recalibrage du
    seuil si besoin ;
  - LLM plus léger ou mis en cache pour réduire les 6–9 s ;
  - déploiement sur un vrai serveur (le Compose et les images sont prêts).

**À dire**

> « Le projet est reproductible : on clone, `docker compose up --build`, et
> tout se prépare. Les images `v1.0.1` sont publiées. Les limites sont
> connues et écrites ; la suite logique, c'est la sécurité de production et le
> suivi de performance. »

---

## Déroulé conseillé pour l'oral

- **10 min de présentation** : diapositives 1, 3, 4, 5, 7, 11, 12, 14, 15,
  16, 17 (survoler 2, 6, 9, 10, 13, 18 en une phrase chacun).
- **8 min de démonstration** : suivre le scénario minuté de
  [`soutenance.md`](soutenance.md) — ouvrir d'abord le poste de quart
  (`http://localhost:5500`) pour montrer l'accueil, le comparateur en direct,
  puis la console (`http://localhost:8501`) pour la prédiction, `/explain`,
  l'assistant, la supervision et le coût.
- **Questions** : la section 3 de `soutenance.md` donne une réponse par
  séance (1 à 12) et le fichier qui la prouve.

## Fichiers à ouvrir le jour J (dans des onglets séparés)

1. `http://localhost:5500` — poste de quart (page d'accueil publique).
2. `http://localhost:8501` — console de maintenance (connectée en technicien).
3. `http://localhost:8000/docs` — Swagger pour `/explain`, `/model`, `/drift`.
4. `docs/model_card.md` — fiche du modèle (limites, seuil, métriques).
5. `docs/adr/009-seuil-par-le-cout.md` — tableau des seuils et décision.
6. Onglet GitHub Actions — run `Projet - CI` du tag `v1.0.1` vert et images
   ghcr (`predimaint:v1.0.1`, `predimaint-ui:v1.0.1`).

## Raccourci : 12 questions du professeur, réponse en une phrase

| Question | Réponse courte |
|---|---|
| Image/cluster v1 clonable sur PC propre ? | Oui : `git clone` puis `cd Projet && docker compose up --build` (ou `pull`), sans `.env` obligatoire ; `prepare` télécharge/entraîne si le modèle manque ; images `v1.0.1` sur ghcr. |
| Pourquoi ces données ? | AI4I 2020 : 10 000 cycles, 3,4 % de pannes, 5 modes physiques, public et reproductible ; SHA-256 + DVC. |
| Traitement des données ? | Nettoyage (aucune valeur manquante, colonnes de fuite écartées), 3 variables dérivées, encodage type, split stratifié 80/20, test isolé. |
| Pourquoi ce modèle ? | Forêt aléatoire + Platt : non-linéarité, interactions, importance des variables, CPU ; baseline logistique F2 0,499. |
| Quelles métriques et pourquoi ? | Rappel/F2 0,853 (critères 0,85/0,80), PR-AUC 0,869, Brier 0,00818, fausses alertes 0,52 %, coût 115 000 DH. |
| Pourquoi le seuil 0,27 ? | Validation croisée + coût (FN 10 000, FP 1 500 DH), 0,37 casse le rappel 0,85, 0,31 choisi sur le test serait du surajustement ; ADR 009. |
| MLflow ? | Run `rf-1.0.0` : params, métriques, modèle, `data_sha256` ; `mlflow.db` local ; DVC reconstruit données + modèle. |
| Problèmes → technologies ? | Voir diapositive 3 : chaque brique répond à un problème (API, DVC, MLflow, Docker, RAG, CI, monitoring). |
| Architecture et inconvénients ? | Deux interfaces → API → modèle/logs/index ; limites : pas de TLS, quota en mémoire, un worker, Ollama optionnel lent, pas de K8s. |
| Frontend/backend documenté ? | Poste de quart HTML/JS et console Streamlit ; routes `/predict`, `/explain`, `/assistant`, `/incident`, `/stats`, `/drift`, `/me`, `/model` ; rôles et codes 401/403/422/429/503. |
| Expliquabilité : pourquoi cette valeur ? | Importance globale + contributions locales (`/explain`) : `wear_torque` +0,4017 sur le cas 0,8694 ; `additive=false`, pas de causalité. |
| Monitoring, latence, drift ? | Middleware + `/stats`, p95 66,8 ms (< 150 ms), LLM 6–9 s optionnel ; dérive = écart des moyennes en écarts-types (0,5, 30 relevés), réentraîner si réelle. |
| Conséquences des scénarios ? | Normal 0 ; TWF 0,9325 ; HDF 0,8151 ; PWF 0,9755 ; OSF 0,3212 ; usé 0,8694 → alerte et fiche, décision humaine. |
| RAG optionnel, règles vs ML ? | Recherche TF-IDF + sémantique optionnelle, refus `PAS_TROUVE`, sources vérifiées, rôles ; ML = risque, règles = seuil/mode/rôles/refus/dérive, humain = arrêt. |

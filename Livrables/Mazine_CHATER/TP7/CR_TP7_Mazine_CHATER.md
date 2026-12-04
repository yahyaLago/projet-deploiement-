# TP7 — Intégrer, surveiller, déployer

**Auteur :** Mazine CHATER  
**Email :** mazine4pro@gmail.com  
**Groupe :** G1 5IADATA Moulay Youssef  
**Date :** 03/12/2026 à 10:20  
**Dépôt :** [projet-deploiement-](https://github.com/yahyaLago/projet-deploiement-), dossier `Livrables/Mazine_CHATER/TP7`

---

## 1. Mise en place

Le projet est dans `Livrables/Mazine_CHATER/TP7`. Le workflow est à la **racine**
du dépôt, dans `.github/workflows/ci.yml` : GitHub ne lit un workflow que là.

```powershell
python -m pytest
```

```text
52 passed, 4 warnings in 96.11s
```

Le code de départ est mon TP6, complété par les trois modules du TP7
(`monitoring.py`, `drift.py`, `simulate.py`) et par la CI et le déploiement.
L'image a été construite et lancée pour de vrai : 1,13 Go, `/health` répond
`{"status":"ok","model_loaded":true,"version":"0.5.0"}`.

Les sorties complètes des huit exercices sont dans `EXERCICES.md` ; ici, je
garde ce qui explique les choix.

## 2. Sprint 1 — l'intégration continue

Le workflow a deux jobs.

| Job | Ce qu'il fait | Ce qu'il attrape |
|---|---|---|
| `test` | installe les bibliothèques puis le package, `ruff`, données, entraînement, `pytest`, garde le modèle en artefact | une dépendance oubliée, une régression, un entraînement cassé |
| `image` | `needs: test`, construit l'image, la lance et l'interroge | un Dockerfile cassé, une image qui ne démarre pas |

**Pourquoi le fichier est-il à la racine ?** GitHub ne cherche les workflows que
dans `.github/workflows/` à la racine du dépôt. Un `ci.yml` posé dans le dossier
du projet ne serait jamais lu, sans aucun message d'erreur : l'onglet Actions
resterait vide. Le dossier du projet est donc déclaré une fois :

```yaml
defaults:
  run:
    working-directory: Livrables/Mazine_CHATER/TP7
```

**Pourquoi l'image n'est-elle publiée que sur un tag ?** Un push sur `main`
produit une image de travail, jetable. Un tag `v0.5.0` est une décision :
« cette version-là est celle qu'on déploie ». Publier à chaque push remplirait
le registre d'images jamais utilisées et rendrait le retour arrière ambigu. La
condition `startsWith(github.ref, 'refs/tags/v')` garde le build pour tous, la
publication pour les versions.

**D'où vient le mot de passe de ghcr.io ?** De `secrets.GITHUB_TOKEN`, un jeton
créé par GitHub pour le run et détruit à sa fin. Il n'est écrit ni dans le
dépôt, ni dans les logs. Le job déclare seulement `permissions: packages: write`.

**Exercice 1 — les quatre variantes cassées.** Le résultat qui compte :

| Variante | Erreur | Ce que montre Actions | Test rouge |
|---|---|---|---|
| A | `working-directory: TP/tp7` | la 1re étape `run` échoue, dossier introuvable | `test_workflow_works_in_the_project_folder` |
| B | `image` sans `needs: test` | l'image se construit **en même temps** que les tests | `test_image_is_built_only_after_green_tests` |
| C | `refs/heads/v` au lieu de `refs/tags/v` | tout est vert, la publication est toujours ignorée | `test_image_is_published_only_for_version_tags_without_a_written_password` |
| D | une tabulation dans le YAML | « Invalid workflow file » : rien ne démarre | 5 tests sur 6 |

Deux laissent la pull request d'apparence normale : **B** et **C**. La plus
dangereuse le jour d'un tag est **B** : C ne publie rien (le déploiement échoue
tout de suite, on le voit), alors que B publie une image **même si les tests
sont rouges**. Une image cassée part en production, et il ne reste que le
retour arrière.

**Exercice 5 — un test de fumée.** J'ai remplacé `maintai.api.main:app` par
`maintai.main:app` dans le `Dockerfile` : `pytest` donne **52 passed**, le
build réussit (code 0), et le conteneur sort en **code 3** avec
`Error loading ASGI app. Could not import module "maintai.main"`.

Pourquoi `pytest` ne voit rien : il importe `maintai.api.main` dans son propre
processus, il n'exécute jamais le `CMD`. Le `docker build` ne fait que copier
des fichiers. D'où l'étape ajoutée au job `image` : elle télécharge l'artefact
du modèle, lance l'image, attend `/health`, exige `model_loaded: true` et envoie
une prédiction. Une trentaine de secondes par run, et c'est la seule
vérification qui porte sur ce qu'on livre vraiment.

## 3. Sprint 2 — surveiller

Trois niveaux, du plus grossier au plus fin :

| Niveau | Question | Outil |
|---|---|---|
| service | répond-il, et quelle version ? | `GET /health` |
| requêtes | se passent-elles bien ? | journal + `GET /stats` |
| modèle | les entrées ressemblent-elles à l'entraînement ? | `logs/predictions.jsonl` + `drift` |

`/health` ne dit **pas** que les prédictions sont bonnes : un modèle peut
répondre `ok` et se tromper sur tout. Seul le troisième niveau peut le voir.

**Le middleware** mesure chaque requête avec `time.perf_counter()`, l'enregistre
dans `RequestStats` et écrit une ligne sur la sortie standard, que
`docker logs` récupère :

```text
2026-12-03 11:24:42,502 INFO POST /v1/predict 200 51.9 ms
```

**La dérive** compare la moyenne des relevés reçus à celle de l'entraînement,
en écarts-types :

```text
écart = |moyenne(reçue) - moyenne(entraînement)| / écart-type(entraînement)
```

Pourquoi diviser ? Pour comparer des variables qui n'ont pas la même unité :
15 °C et 5 % de charge ne sont pas comparables en valeur brute. Le seuil est
0,5. En dessous de 30 relevés, le programme refuse de conclure : une moyenne
sur cinq points ne veut rien dire.

Mesures réelles sur l'image :

| Relevés envoyés | Écart `temperature_c` | Code de sortie |
|---|---|---|
| 40 normaux | 0,05 | 0 |
| + 40 à +15 °C | 0,78 | 1 |

L'écart de 0,78 et non 1,50 : le journal contenait encore les 40 relevés
normaux, la moyenne se situe à mi-chemin (+7,5 °C, soit 0,75 écart-type).

**Exercice 2 — combien de relevés chauds ?** Avec 50 normaux puis k chauds :

```text
e(k) = 15k / (10 × (50 + k)) = 1,5k / (50 + k) > 0,5  →  k > 25
```

Le plus petit k est **26** ; k = 25 tombe pile sur 0,500. Mesure : 0,49 avec
k = 25 (code 0), 0,52 avec k = 26 (code 1). Avec 500 relevés normaux, il faut
**251** chauds : dix fois plus. L'alarme ne dépend donc pas du nombre de
relevés chauds mais de leur **part** dans le journal.

**Exercice 3 — une fenêtre récente.** Même journal (200 normaux + 40 chauds) :

| Fenêtre | Écart | Verdict |
|---|---|---|
| tout (240) | 0,21 | ok |
| `--last 100` | 0,59 | DÉRIVE |
| `--last 50` | 1,19 | DÉRIVE |
| `--last 30` | 1,53 | DÉRIVE |

J'ai donc ajouté `--last N` à `drift.py`, avec son test. Une machine qui envoie
un relevé par minute : je prendrais **N = 60** (la dernière heure). Petite
fenêtre pour répondre à « et maintenant ? », grande fenêtre pour une usure
lente ; 30 est le plancher en dessous duquel aucune des deux n'est fiable.

**Exercice 6 — la requête la plus lente.** `max_latency_ms` ajouté à
`/stats` :

```text
{"requests":101,"errors":0,"mean_latency_ms":49.5,"max_latency_ms":63.8,"by_status":{"200":101}}
```

Le maximum vaut 1,3 × la moyenne, pas dix : les 100 requêtes sont identiques.
Le maximum montre « parfois c'est lent », la moyenne le cache. On préfère
souvent un p95 parce que le maximum est un unique événement (démarrage à froid,
ramasse-miettes) ; pour le calculer il faut garder **toutes** les durées, pas
seulement une somme et un maximum.

## 4. Sprint 3 — publier et déployer

Un tag `v*` doit publier `ghcr.io/<compte>/maintai:<tag>`. La machine de
déploiement ne reçoit que `deploy/compose.yaml`, un `.env` et l'artefact
`maintai-modele` du run : ni Python, ni code source.

**Le tag a été poussé, et la publication a échoué.** Le job `test` et le test
de fumée passent ; l'étape « Publier l'image » renvoie :

```text
error from registry: permission_denied: write_package
```

Ce n'est pas un bug du workflow. Le paquet `ghcr.io/yahyalago/maintai` existe
déjà : il a été publié aujourd'hui à 11:16 depuis un **autre** dépôt de Yahya
(`repo-test-s9`, visible dans le label `org.opencontainers.image.source`). Un
`GITHUB_TOKEN` ne peut écrire que dans un paquet rattaché à **son** dépôt, et
je n'ai pas les droits pour le rattacher (sur ce dépôt je suis `push`, pas
`admin`). Le nom `maintai` est donc déjà pris, et je ne peux ni le revendiquer
ni changer sa visibilité.

**La solution appliquée** : publier l'image depuis mon compte, sous
`ghcr.io/mazhine/maintai:v0.5.0`, puis la rendre publique. J'ai demandé à
GitHub le droit `write:packages`, poussé l'image (1,13 Go), et changé la
visibilité dans les réglages du paquet. Vérification :

```text
docker logout ghcr.io
docker rmi ghcr.io/mazhine/maintai:v0.5.0 maintai:0.5.0 maintai:0.5.2
docker pull ghcr.io/mazhine/maintai:v0.5.0
Status: Downloaded newer image for ghcr.io/mazhine/maintai:v0.5.0
```

Le `pull` se fait **sans aucun identifiant** : c'est la preuve que le paquet
est public. Le digest est le même que celui de l'image construite en local
(`sha256:a1667a81…`).

**Le vrai test sur ce PC.** Le conteneur est lancé depuis un dossier qui ne
contient que le `.env`, `data/sensors.csv` et `models/` — pas un seul `.py` :

```text
health : {"status":"ok","model_loaded":true,"version":"0.5.0"}

50 relevés normaux  -> drift 0.02  ok        code 0
50 relevés +15 °C   -> drift 0.76  DÉRIVE    code 1

stats : {"requests":101,"errors":0,"mean_latency_ms":51.8,
         "max_latency_ms":60.9,"by_status":{"200":101}}
```

**Un piège rencontré, et il vaut la peine d'être noté.** Au premier lancement,
`/health` a répondu `model_loaded:false`. Le `model.joblib` était bien monté,
mais le chargeur lit aussi `model_info.json` (noms des features, seuil) : avec
un seul fichier, il échoue et l'API répond 503 à chaque prédiction. L'artefact
`maintai-modele` du CI contient **tout** `models/` ; sur un PC de déploiement,
il faut donc dézipper l'artefact entier, pas seulement le `.joblib`. C'est la
version « il manque un fichier » du piège « models n'est pas à côté de
compose.yaml » du polycopié.

**Le retour arrière tient en une ligne** : `MAINTAI_IMAGE` passe de `v0.5.1` à
`v0.5.0`, puis `docker compose up -d`. L'image existe déjà, rien n'est
recompilé.

**Exercice 4 — quelle version tourne ?** J'ai ajouté `version` à `/health`.
Le test existant `test_health` a échoué, comme prévu :

```text
AssertionError: assert {'status': 'ok', 'model_loaded': True, 'version': '0.5.0'}
                     == {'status': 'ok', 'model_loaded': True}
```

Il comparait la réponse entière à un dictionnaire littéral : un champ de plus
le cassait. J'ai changé **le test**, pas le champ : un test qui interdit
d'ajouter un champ transforme chaque évolution en régression. Renommer
`status`, en revanche, aurait été une rupture : c'est la route que lit une
supervision (`healthcheck`, `readinessProbe`, un uptime monitor), et elle est
documentée dans `/docs`. Ajouter un champ est additif, renommer est un
changement de contrat.

Mesure : promotion en `0.5.2`, `/health` répond `"version":"0.5.2"` ; retour
en `0.5.0`, il répond `"version":"0.5.0"`.

**Exercice 7 — préproduction puis production.** Faute de trois PC, la
production est un conteneur sur le port 8000 (l'image publique `v0.5.0` tirée
de ghcr), la préproduction un conteneur `0.5.2` sur 8001 (construit en local
pour la candidate), et le troisième « PC » est la machine hôte qui interroge
les deux par HTTP. Quatre critères mesurables :

| Critère | Attendu | Obtenu |
|---|---|---|
| `/health` préprod | ok, modèle chargé, version 0.5.2 | conforme |
| même relevé sur les deux | même probabilité | 0,9475 et 0,9475 |
| dérive en préprod | détectée | 1,52 DÉRIVE |
| `/stats` préprod | 0 erreur 5xx | 43 requêtes, 0 erreur |

Décision : promotion. La production est interrompue quelques secondes (le
conteneur est recréé sur le même port) ; zéro interruption demanderait deux
répliques derrière un reverse proxy. Si le passage devenait automatique, ce
serait du **déploiement continu** ; aujourd'hui c'est de la **livraison
continue** : la CI publie, un humain change la ligne du `.env`.

## 5. Exercice 8 — l'enquête sur l'incident

300 relevés, un toutes les 5 minutes, sur 24 h. Plainte : « beaucoup d'alertes
cette nuit ».

| Variable | Jour | Nuit | Rapport |
|---|---|---|---|
| `temperature_c` | 60,47 | 59,90 | 0,99 |
| `vibration_mm_s` | 2,97 | 6,20 | **2,09** |
| `load_pct` | 58,88 | 62,33 | 1,06 |
| `failure_probability` | 0,13 | 0,42 | 3,31 |

Part d'alertes : 14 % le jour, **51 %** la nuit. Une seule variable a bougé :
la vibration, doublée, en rampe entre 20 h et 21 h puis en plateau. La
température est stable et la corrélation vibration/température vaut 0,03 : il
n'y a **aucune signature thermique**. Une usure de roulement ajouterait de la
friction, donc de la chaleur ; ici, seule la mesure de vibration change.

Conclusion : le **capteur de vibration** est le premier suspect (fixation,
câble, calibration). S'il est vérifié et jugé bon, on inspecte le roulement à
l'arrêt suivant, car une vibration qui double reste un signal d'usure possible.
À noter aussi : `runtime_hours` saute de ±19 000 entre deux relevés, avec 152
baisses — ce compteur n'en est pas un, ce qui invite à se méfier du jeu de
données lui-même.

La note de cinq lignes pour la maintenance est dans `EXERCICES.md`.

## 6. Comparaison : MLflow + Docker + Actions, Kubeflow, Azure ML

| Critère | Notre chaîne | Kubeflow | Azure ML |
|---|---|---|---|
| Où ça tourne | PC du développeur, runners GitHub, un PC de déploiement | un cluster Kubernetes | le cloud Azure, compute managé |
| À installer ou payer | Docker Desktop, un compte GitHub | Kubernetes, kubectl, stockage, beaucoup d'administration | un abonnement, un workspace, des quotas |
| Suivi des expériences | MLflow en local (`mlflow.db`, `mlruns/`) | Kubeflow Pipelines | expériences et registre Azure ML |
| Pipeline planifié | non : la CI part sur un push | oui | oui |
| Mise en service | image ghcr.io + `compose up` | KServe | endpoints managés |
| Surveillance | `/stats`, journal, `drift` maison | à assembler (KServe, Prometheus, Grafana) | intégrée : dérive des données et du modèle |
| Quand ça vaut la complexité | une équipe, un modèle, un faible trafic | plusieurs modèles et équipes, GPU partagé | production avec autoscaling, conformité, audit |

Pour MaintAI aujourd'hui, notre chaîne suffit : un modèle, un trafic faible,
une machine. Je changerais d'avis si le modèle servait plusieurs équipes, si le
trafic imposait de répliquer l'API, ou si la conformité demandait un journal
d'audit et des sauvegardes gérées.

## 7. Décision : l'ADR 006

Dans `docs/adr/006-deploiement.md`. En deux phrases : un tag `v*` publie
l'image sur ghcr.io, et la machine de déploiement ne reçoit que le
`compose.yaml`, un `.env` et l'artefact du modèle ; le retour arrière consiste à
remettre le tag précédent dans `MAINTAI_IMAGE`, puis à relancer
`docker compose up -d`.

## 8. Questions de compréhension

1. **Que vérifie la CI, et que ne vérifie-t-elle pas ?** Elle vérifie
   l'installation, le style, l'entraînement, les tests, le build et (avec
   l'étape de fumée) que l'image démarre et répond. Elle ne vérifie ni la
   qualité du modèle, ni le réseau du client, ni le comportement sur plusieurs
   machines.
2. **Pourquoi publier seulement sur un tag ?** Parce qu'un tag est une décision
   de version ; publier à chaque push rendrait le retour arrière ambigu.
3. **D'où vient le mot de passe de ghcr.io ?** De `secrets.GITHUB_TOKEN`,
   créé pour le run et détruit à sa fin.
4. **`/health` répond `ok` mais les prédictions sont fausses : quel niveau le
   voit ?** Le troisième, la dérive, qui compare les entrées reçues à celles de
   l'entraînement.
5. **Pourquoi une fenêtre `--last` ?** Parce qu'un journal qui grossit dilue
   les relevés chauds : 40 chauds dans 240 donnent 0,21, seuls ils donnent
   1,53. La dérive est une propriété du rapport, pas du relevé.
6. **Pourquoi un test de fumée si les tests passent ?** Parce que `pytest`
   importe le module dans son processus et ne lit jamais le `CMD` : 52 tests
   verts, build vert, conteneur mort. Le fumée teste l'image, pas le code.

## 9. Le rendu Git

- Dossier : `Livrables/Mazine_CHATER/TP7`
- Workflow : `.github/workflows/ci.yml` (racine du dépôt)
- `EXERCICES.md` : les 8 exercices, prédictions, sorties, écarts
- `exos/` : variantes de CI, `incident.jsonl`, scripts d'analyse
- Avant commit : ni `.env`, ni `models/`, ni `logs/`, ni `data/*.csv` — tous
  ignorés par le `.gitignore` du dossier.

## 10. Ce qui reste flou

- Le lien entre la dérive et la décision de réentraîner : à partir de quel
  écart, et pendant combien de temps, faut-il réentraîner ?
- Le coût réel d'un runner GitHub pour un projet qui grossirait.
- Le temps de bascule réel d'un endpoint managé Azure ML, comparé à notre
  `docker compose up -d`.

## 11. Ce qui reste à débloquer

Le run du tag `v0.5.0` reste rouge, uniquement sur « Publier l'image ». Tant
que le paquet `ghcr.io/yahyalago/maintai` appartient à l'autre dépôt de Yahya
(`repo-test-s9`), le `GITHUB_TOKEN` de ce dépôt n'a pas le droit d'y écrire.
Deux gestes le débloqueraient, et aucun ne dépend de moi :

1. Yahya rattache le paquet `maintai` à ce dépôt (page du paquet → *Connect
   repository*), ou le supprime s'il ne sert plus ;
2. Yahya me passe `admin` sur le dépôt, ce qui donne aussi la main sur le
   paquet.

En attendant, l'image publiée sous `ghcr.io/mazhine/maintai:v0.5.0` est
publique, tirée sans identifiant et testée sur ce PC : la chaîne complète
(construire → publier → tirer → lancer → simuler → mesurer) a bien été
déroulée de bout en bout.

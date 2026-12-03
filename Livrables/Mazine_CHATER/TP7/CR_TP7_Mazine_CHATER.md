# TP7 — Intégrer, surveiller, déployer

**Auteur :** Mazine CHATER  
**Email :** mazine4pro@gmail.com  
**Groupe :** G1 5IADATA Moulay Youssef  
**Date :** 03/12/2026 à 10:20  
**Dépôt :** [projet-deploiement-](https://github.com/yahyaLago/projet-deploiement-), dossier `Livrables/Mazine_CHATER/TP7`

---

## 1. Mise en place

Le projet est dans `Livrables/Mazine_CHATER/TP7`. Le workflow est à la racine
du dépôt, dans `.github/workflows/ci.yml` : GitHub ne lit un workflow que là.

Dernière ligne de `python -m pytest` après la mise en place :

```
50 passed, 4 warnings in 96.11s
```

Le code de départ est repris de mon TP6, puis complété par les trois modules
du TP7 (`monitoring.py`, `drift.py`, `simulate.py`) et par les deux fichiers
de CI et de déploiement. L'image a ensuite été construite et lancée pour de
vrai (`docker build -t maintai:0.5.0 .`, puis `docker run` avec `models/`,
`data/` et `logs/` montés) : `/health` répond `{"status":"ok","model_loaded":true}`
et une machine chaude reçoit `failure_probability: 0.9475`, `alert: true`.

## 2. Sprint 1 : le fichier `ci.yml`

Le workflow a deux jobs.

**Job `test`** — sur une machine Ubuntu neuve :

```yaml
- uses: actions/checkout@v5
- uses: actions/setup-python@v6
  with:
    python-version: "3.11"
    cache: pip
    cache-dependency-path: Livrables/Mazine_CHATER/TP7/requirements.txt
- run: |
    pip install -r requirements.txt
    pip install -e .
- run: ruff check maintai tests ui
- run: |
    python -m maintai.dataset
    python -m maintai.train
- run: pytest
- uses: actions/upload-artifact@v6
  with:
    name: maintai-modele
    path: |
      Livrables/Mazine_CHATER/TP7/models/
      Livrables/Mazine_CHATER/TP7/data/sensors.csv
```

**Job `image`** — seulement si `test` est vert :

```yaml
needs: test
permissions:
  contents: read
  packages: write
steps:
  - uses: actions/checkout@v5
  - run: docker build -t maintai:ci .
  - name: Publier l'image (tags v* seulement)
    if: startsWith(github.ref, 'refs/tags/v')
    run: |
      IMAGE=ghcr.io/${GITHUB_REPOSITORY_OWNER,,}/maintai:${GITHUB_REF_NAME}
      echo "${{ secrets.GITHUB_TOKEN }}" | docker login ghcr.io -u "${{ github.actor }}" --password-stdin
      docker tag maintai:ci "$IMAGE"
      docker push "$IMAGE"
```

| Question | Réponse |
|---|---|
| lien du run (onglet Actions) | à compléter après le premier push |
| durée | à mesurer sur GitHub ; en local, `pytest` prend 96 s et le premier `docker build` environ 1 min (téléchargement des roues) |
| étape en échec | aucune : `50 passed` et `ruff` propre en local |
| étapes et job « skipped » | sans tag, l'étape « Publier l'image » est ignorée |
| tests en échec | aucun |

**Piège.** Un `ci.yml` resté dans `TP/TP7/.github/workflows/` ne serait pas lu :
l'onglet Actions resterait vide, sans message d'erreur. GitHub ne cherche les
workflows qu'à la racine du dépôt.

**Pourquoi ne pas fusionner une pull request rouge ?** Parce que le run rouge
signifie qu'une commande qui marchait ne marche plus. Fusionner revient à
livrer une version dont on sait qu'elle casse quelque chose.

## 3. Sprint 2 : surveiller

Mesures faites en local, sur l'image `maintai:0.5.0` construite plus haut
(`docker run` avec `models/`, `data/` et `logs/` montés), puis
`python -m maintai.simulate` et `python -m maintai.drift` depuis l'hôte.

Trois lignes de `docker logs maintai-test` :

```
2026-12-03 11:23:51,252 INFO GET /health 200 1.9 ms
2026-12-03 11:24:42,502 INFO POST /v1/predict 200 51.9 ms
2026-12-03 11:24:47,882 INFO GET /stats 200 1.6 ms
```

Réponse de `GET /stats` après 85 requêtes :

```json
{"requests": 85, "errors": 0, "mean_latency_ms": 50.6, "by_status": {"200": 83, "401": 1, "404": 1}}
```

La moyenne est dominée par les 80 `POST /v1/predict` (≈ 52 ms chacun) : c'est
exactement le défaut d'une moyenne, qui cache les requêtes lentes ou rapides.
`errors` reste à 0 : aucune réponse 5xx.

| Relevés envoyés | Commande | Sortie de `python -m maintai.drift` (variable, écart) | Code de sortie |
|---|---|---|---|
| 40 normaux | `simulate --key demo123 --n 40` | `temperature_c` écart 0,05 → ok | 0 |
| + 40 à +15 °C | `simulate --key demo123 --n 40 --hotter 15 --seed 2` | `temperature_c` écart 0,78 → DÉRIVE | 1 |

Sorties complètes :

```
41 relevés reçus, comparés à 5000 relevés d'entraînement
  temperature_c    écart  0.05   ok
  vibration_mm_s   écart  0.02   ok
  load_pct         écart  0.00   ok
  runtime_hours    écart  0.03   ok
Pas de dérive.
```

```
81 relevés reçus, comparés à 5000 relevés d'entraînement
  temperature_c    écart  0.78   DÉRIVE
  vibration_mm_s   écart  0.03   ok
  load_pct         écart  0.06   ok
  runtime_hours    écart  0.06   ok
Dérive sur : temperature_c. Vérifiez les capteurs, puis réentraînez si besoin.
```

**Pourquoi 0,78 et pas 1,50 ?** Parce que le journal s'accumule. Les 40 relevés
normaux sont restés dans `logs/predictions.jsonl` : la moyenne des 81 relevés
reçus se situe à mi-chemin, vers +7,5 °C, soit 0,75 écart-type. Si le journal
ne contenait que les relevés chauds, l'écart serait de 15 ÷ 10 = 1,50. **Même
relevé, écart deux fois plus grand selon ce que le journal contient déjà.**
C'est la limite de la méthode : elle mesure une moyenne, pas un événement.

Les autres variables restent sous 0,1 : la dérive est bien isolée sur la
température, et elle seule.

## 4. Sprint 3 : publier et déployer

Nom complet de l'image publiée (dernière ligne de l'étape « Publier l'image »).
Déduit du workflow et du propriétaire du dépôt, à confirmer au premier tag :

```
ghcr.io/yahyalago/maintai:v0.5.0
```

Sur le PC de déploiement, sortie de `docker compose ps` :

```
à compléter sur le PC du camarade
```

| Essai, depuis un **autre** PC | Adresse utilisée | Réponse |
|---|---|---|
| `GET /health` | `http://<IP>:8000/health` | à compléter |
| l'interface Streamlit | `http://<IP>:8501` | à compléter |
| `simulate --url ... --hotter 15` | `http://<IP>:8000` | à compléter |

Sortie de `docker compose exec api python -m maintai.drift` sur le PC de
déploiement :

```
à compléter
```

**Pourquoi l'écart est-il plus grand ici qu'au sprint 2, pour des relevés aussi
chauds ?** Parce que le journal s'accumule. Au sprint 2, il contenait déjà les
40 relevés normaux : la moyenne des relevés reçus se situe à mi-chemin, vers
+7,5 °C, soit 0,78 écart-type mesuré. Sur le PC de déploiement, le journal ne
contient que les relevés chauds : la moyenne est à +15 °C, soit 1,50 écart-type.
Le même relevé chaud paraît donc deux fois plus décalé quand il est seul dans
le journal.

Mise à jour puis retour arrière :

| étape | Valeur de `MAINTAI_IMAGE` | Version affichée dans `/docs` | Durée |
|---|---|---|---|
| version 1 | `.../maintai:v0.5.0` | 0.5.0 | à mesurer |
| version 2 | `.../maintai:v0.5.1` | 0.5.1 | à mesurer |
| retour arrière | `.../maintai:v0.5.0` | 0.5.0 | à mesurer |

**Que faut-il sur le PC de déploiement ?** Docker, le dossier `deploy/` (le
`compose.yaml` et un `.env`), et l'artefact `maintai-modele` dézippé à côté
(`models/`, `data/`). **Ce qui n'y est pas :** Python, le code source, les
dépendances, le fichier `.env` du dépôt.

## 5. Comparaison : MLflow + Docker + GitHub Actions, Kubeflow, Azure ML

| Critère | Notre chaîne (MLflow, DVC, Docker, Actions) | Kubeflow | Azure ML |
|---|---|---|---|
| Où ça tourne | PC du développeur, runners GitHub, un PC de déploiement | un cluster Kubernetes (local ou cloud) | le cloud Azure, sur du compute managé |
| Ce qu'il faut installer ou payer | Docker Desktop, un compte GitHub ; pas de serveur | Kubernetes, kubectl, stockage, beaucoup d'administration | un abonnement Azure, un workspace, des quotas de calcul |
| Suivi des expériences | MLflow en local (`mlflow.db`, `mlruns/`) | Kubeflow Pipelines et ses métadonnées | expériences et registre de modèles dans Azure ML Studio |
| Pipeline d'entraînement planifié | non : la CI part sur un push, pas à l'heure | oui, pipelines et exécutions planifiées | oui, pipelines planifiés |
| Mise en service du modèle | image ghcr.io + `compose up` | KServe / InferenceService sur le cluster | endpoints managés (temps réel ou batch) |
| Surveillance | `/stats`, journal, `drift` maison | à assembler (KServe, Prometheus, Grafana) | surveillance intégrée : dérive des données et du modèle |
| Quand ça vaut la complexité | une équipe, un modèle, un faible trafic | plusieurs modèles et équipes, besoin de GPU partagé | production avec autoscaling, conformité, audit |

**Pour MaintAI aujourd'hui :** notre chaîne suffit. Un seul modèle, un trafic
faible, une machine : Kubernetes ou Azure ML apporteraient surtout des choses
à administrer. Je changerais d'avis si le modèle devait servir plusieurs
équipes, si le trafic imposait de répliquer l'API, ou si des exigences de
conformité demandaient un journal d'audit et des sauvegardes gérées.

## 6. Décision : l'ADR 006

L'ADR est dans `docs/adr/006-deploiement.md`. En deux phrases : l'image est
publiée sur ghcr.io par un tag `v*`, et la machine de déploiement ne reçoit que
le `compose.yaml`, un `.env` et l'artefact du modèle ; le retour arrière
consiste à remettre le tag précédent dans `MAINTAI_IMAGE`, puis à relancer
`docker compose up -d`.

## 7. Questions de compréhension

1. **Que vérifie l'intégration continue, et que ne vérifie-t-elle pas ?**
   Elle vérifie que le code s'installe, respecte le style, s'entraîne, passe
   les tests et construit une image, sur une machine neuve. Elle ne vérifie ni
   la qualité du modèle, ni le réseau du client, ni qu'un conteneur démarré
   répond vraiment.

2. **Pourquoi l'image n'est-elle publiée que pour un tag `v*` ?**
   Parce qu'un tag est une décision de version. Publier à chaque push
   remplirait le registre d'images intermédiaires et rendrait le retour
   arrière ambigu.

3. **D'où vient le mot de passe de ghcr.io ?**
   De `secrets.GITHUB_TOKEN`, un jeton créé par GitHub pour le run et expiré à
   sa fin. Il n'est écrit ni dans le dépôt ni dans les logs.

4. **`/health` répond `ok` mais les prédictions sont fausses : quel niveau de
   surveillance le voit ?** Le troisième : la comparaison des relevés reçus aux
   données d'entraînement (`drift`). `/health` ne teste que le processus et le
   chargement du modèle, `/stats` que le comportement des requêtes.

## 8. Le rendu Git

- Lien de la pull request : à compléter
- La CI est verte sur la pull request : à vérifier après le push
- Le tag `tp7` existe sur GitHub : à créer en fin de séance
- `git status` avant le commit : ni `.env`, ni `models/`, ni `logs/`, ni
  `data/*.csv` (tous ignorés par le `.gitignore` du dossier)

## 9. Ce qui reste flou

- Le lien entre la dérive et la décision de réentraîner : à quel point faut-il
  laisser dériver avant de réentraîner ?
- Le coût réel d'un runner GitHub pour un projet qui grossirait.
- La différence pratique entre un endpoint managé Azure ML et notre
  `compose up`, en termes de temps de bascule.

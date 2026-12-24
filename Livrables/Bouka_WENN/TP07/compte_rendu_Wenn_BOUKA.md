# Compte rendu · TP7 : intégration continue, surveillance et déploiement

**Auteur :** Wenn BOUKA  
**Groupe :** G1 5IADATA Moulay Youssef  
**Date :** 03/12/2026  
**Dépôt du projet (CI, image, tags) :** [wennbm06-afk/WennTP7](https://github.com/wennbm06-afk/WennTP7), dossier `TP/TP7`  
**Rendu :** [projet-deploiement-](https://github.com/yahyaLago/projet-deploiement-), dossier `Livrables/Bouka_WENN/TP07`

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP7.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).

---

## 1. Mise en place (dans `TP/TP7`)

Où se trouve votre fichier `ci.yml` dans le dépôt (chemin complet depuis la racine) ?

`.github/workflows/ci.yml` (à la racine du dépôt `wennbm06-afk/WennTP7`, et non dans `TP/TP7`).

Dernière ligne de `python -m pytest` après la mise en place :

```
8 failed, 42 passed, 4 warnings in 15.78s
```

## 2. Sprint 1 : le fichier ci.yml

Votre fichier `ci.yml` (les deux jobs) :

```yaml
# Intégration continue de MaintAI (TP7).
# GitHub ne lit ce fichier qu'à la racine du dépôt : .github/workflows/ci.yml
# À chaque push sur main et à chaque pull request : lint, entraînement, tests, image Docker.
# À chaque tag v* (v0.5.0, v0.5.1...) : l'image est en plus publiée sur ghcr.io.

name: ci

on:
  push:
    branches: [main]
    tags: ["v*"]
  pull_request:

defaults:
  run:
    working-directory: TP/TP7          # le projet est dans ce dossier du dépôt

jobs:
  test:
    runs-on: ubuntu-latest             # une machine Linux neuve, prêtée par GitHub
    steps:
      - uses: actions/checkout@v5      # 1. récupérer le code du commit
      - uses: actions/setup-python@v6  # 2. installer Python, comme sur nos PC
        with:
          python-version: "3.11"
          cache: pip
          cache-dependency-path: TP/TP7/requirements.txt
      - run: pip install -r requirements.txt   # 3. les bibliothèques...
      - run: pip install -e .                  #    ... puis le package maintai
      - run: ruff check maintai tests ui       # 4. le style
      - run: python -m maintai.dataset         # 5. les données (data/sensors.csv)...
      - run: python -m maintai.train           #    ... puis le modèle (models/)
      - run: python -m pytest                  # 6. les tests
      - uses: actions/upload-artifact@v6       # 7. le modèle produit, téléchargeable depuis la page du run
        with:
          name: maintai-modele
          path: |
            TP/TP7/models/
            TP/TP7/data/sensors.csv

  image:
    needs: test                        # ne démarre que si le job test est vert
    runs-on: ubuntu-latest
    permissions:
      contents: read                   # lire le code du dépôt
      packages: write                  # publier l'image sur ghcr.io
    steps:
      - uses: actions/checkout@v5
      - run: docker build -t maintai:ci .
      - name: Publier l'image (tags v* seulement)
        if: startsWith(github.ref, 'refs/tags/v')   # seulement pour un tag v*
        run: |
          IMAGE=ghcr.io/${GITHUB_REPOSITORY_OWNER,,}/maintai:${GITHUB_REF_NAME}
          echo "${{ secrets.GITHUB_TOKEN }}" | docker login ghcr.io -u "${{ github.actor }}" --password-stdin
          docker tag maintai:ci "$IMAGE"
          docker push "$IMAGE"
          echo "Image publiée : $IMAGE"
```

Le premier run de la pull request :

| Question | Réponse |
|---|---|
| lien du run (onglet Actions) | https://github.com/wennbm06-afk/WennTP7/actions/runs/47085655962 |
| durée | 1 min 11 s |
| étape en échec | `python -m pytest` (toutes les étapes avant, dont `ruff`, l'entraînement, sont vertes) |
| étapes et job « skipped » | l'étape `upload-artifact` du job `test`, et tout le job `image` (`needs: test`) |
| tests en échec (journal de l'étape rouge) | 5 tests de `tests/test_monitoring.py` : journal des requêtes, `/stats`, journal des prédictions, dérive sur `temperature_c`, code de sortie de `drift` (5 failed, 45 passed) |

**Piège.** Avec `ci.yml` resté dans `TP/TP7/.github/workflows/`, que montre l'onglet Actions ? Pourquoi ?

Rien : aucun run ne démarre. GitHub ne lit les workflows que dans `.github/workflows/` à la racine du dépôt ; un `.github` placé dans un sous-dossier est un dossier ordinaire.

Pourquoi ne faut-il pas fusionner une pull request rouge ?

Parce que `main` doit toujours passer les tests : fusionner un run rouge y fait entrer du code cassé (ici, une API qui ne journalise rien et une dérive jamais détectée), que tout le monde récupère ensuite et qui peut être publié au prochain tag.

## 3. Sprint 2 : surveiller

Trois lignes de `docker compose logs api` :

```
api-1  | 2026-12-03 22:11:11,182 INFO GET /health 200 18.9 ms
api-1  | 2026-12-03 22:11:46,573 INFO POST /v1/predict 503 6.4 ms
api-1  | 2026-12-03 22:17:46,512 INFO POST /v1/predict 200 237.6 ms
```

(Le 503 : premier essai avant d'avoir placé `models/` à côté de `compose.yaml`.)

Réponse de `GET /stats` après vos essais :

```
{"requests":100,"errors":0,"mean_latency_ms":2.9,"by_status":{"200":100}}
```

| Relevés envoyés | Commande | Sortie de `python -m maintai.drift` (variable, écart) | Code de sortie |
|---|---|---|---|
| normaux | `simulate --key ...` | temperature_c 0.02, vibration_mm_s 0.06, load_pct 0.02, runtime_hours 0.12 : pas de dérive | 0 |
| puis plus chauds | `simulate --key ... --hotter 15 --seed 2` | **temperature_c 0.76 DÉRIVE**, vibration_mm_s 0.03, load_pct 0.04, runtime_hours 0.13 | 1 |

Le run de la pull request après le sprint 2 : lien, durée, résultat.

https://github.com/wennbm06-afk/WennTP7/actions/runs/47089589089 · 2 min 31 s · **vert** (50 passed ; job `image` vert, étape « Publier l'image » ignorée hors tag).

## 4. Sprint 3 : publier et déployer

Le nom complet de l'image publiée (dernière ligne de l'étape « Publier l'image ») :

```
ghcr.io/wennbm06-afk/maintai:v0.5.0
```

Sur le PC de déploiement (prénom du membre : Wenn), sortie de `docker compose ps` :

```
NAME                 IMAGE                                 COMMAND                  SERVICE   CREATED          STATUS          PORTS
maintai-prod-api-1   ghcr.io/wennbm06-afk/maintai:v0.5.0   "uvicorn maintai.api…"   api       27 seconds ago   Up 12 seconds   0.0.0.0:8000->8000/tcp, [::]:8000->8000/tcp
maintai-prod-ui-1    ghcr.io/wennbm06-afk/maintai:v0.5.0   "python -m streamlit…"   ui        20 seconds ago   Up 8 seconds    0.0.0.0:8501->8501/tcp, [::]:8501->8501/tcp
```

| Essai, depuis un **autre** PC | Adresse utilisée | Réponse |
|---|---|---|
| `GET /health` | `http://<IP Wi-Fi>:8000/health`, depuis un téléphone sur le même Wi-Fi | `{"status":"ok","model_loaded":true}` |
| l'interface Streamlit | `http://<IP Wi-Fi>:8501`, depuis le même téléphone | page « MaintAI · prédiction de panne » : 5000 relevés, taux de panne 13.6 %, température moyenne 59.8 °C |
| `simulate --url ... --hotter 15` | `http://localhost:8000` (lancé sur le PC de déploiement) | `50 relevés envoyés à http://localhost:8000 : 16 alertes` |

Sortie de `docker compose exec api python -m maintai.drift` sur le PC de déploiement :

```
50 relevés reçus, comparés à 5000 relevés d'entraînement
  temperature_c    écart  1.48   DÉRIVE
  vibration_mm_s   écart  0.06   ok
  load_pct         écart  0.02   ok
  runtime_hours    écart  0.12   ok
Dérive sur : temperature_c. Vérifiez les capteurs, puis réentraînez si besoin.
```

Pourquoi l'écart de `temperature_c` est-il plus grand ici qu'au sprint 2, pour des relevés aussi chauds ?

`drift` compare la moyenne de **tous** les relevés du journal `logs/predictions.jsonl`. Au sprint 2, ce journal contenait 50 relevés normaux puis 50 relevés à +15 °C : la hausse était diluée de moitié (écart ≈ 1,5 / 2 = 0,76). Sur le PC de déploiement, le conteneur part d'un journal vide et n'a reçu que les 50 relevés chauds : l'écart vaut 15 °C / σ (10 °C) ≈ 1,5.

Mise à jour puis retour arrière :

| Étape | Valeur de `MAINTAI_IMAGE` | Version affichée dans `/docs` | Durée |
|---|---|---|---|
| version 1 | `ghcr.io/wennbm06-afk/maintai:v0.5.0` | 0.5.0 | premier déploiement |
| version 2 | `ghcr.io/wennbm06-afk/maintai:v0.5.1` | 0.5.1 | ≈ 8 min : 7 min 36 s de téléchargement de l'image (connexion lente), puis ≈ 26 s de démarrage |
| retour arrière | `ghcr.io/wennbm06-afk/maintai:v0.5.0` | 0.5.0 | ≈ 18 s : l'image est déjà en cache sur le PC, aucun téléchargement |

Que faut-il sur le PC de déploiement ? Qu'est-ce qui n'y est **pas** ?

Il faut Docker, un dossier avec `compose.yaml`, un `.env` écrit à la main (`MAINTAI_IMAGE` et la clé API) et les dossiers `models/` et `data/` de l'artefact `maintai-modele`. Il n'y a **ni Python, ni le code source, ni Git, ni `Dockerfile`** : l'image est téléchargée depuis ghcr.io, jamais construite sur place.

## 5. Comparaison : MLflow + Docker + GitHub Actions, Kubeflow, Azure ML

Une page au plus. Complétez le tableau avec la démonstration et vos lectures.

| Critère | Notre chaîne (MLflow, DVC, Docker, Actions) | Kubeflow | Azure ML |
|---|---|---|---|
| Où ça tourne | nos PC, les machines GitHub Actions, n'importe quel PC avec Docker | un cluster Kubernetes (sur site ou dans le cloud) | le cloud Microsoft Azure (espace de travail Azure ML) |
| Ce qu'il faut installer ou payer | outils gratuits et open source ; GitHub Actions et ghcr.io gratuits pour un dépôt public | un cluster Kubernetes à installer, administrer et payer (machines) ; Kubeflow lui-même est gratuit | un abonnement Azure : on paie le calcul, le stockage et les points de terminaison utilisés |
| Suivi des expériences | MLflow (`mlflow.db`), données versionnées par DVC | composant Experiments / Kubeflow Pipelines (métadonnées des runs) ; MLflow peut s'y brancher | suivi des jobs intégré, compatible avec l'API MLflow |
| Pipeline d'entraînement planifié | pas de planificateur : CI à chaque push (on pourrait ajouter un `schedule:` dans Actions) | Kubeflow Pipelines : étapes en conteneurs, exécutions planifiées et récurrentes | pipelines Azure ML, planifiés ou déclenchés |
| Mise en service du modèle | image Docker publiée sur un tag, `docker compose` sur un PC ; retour arrière en changeant le tag dans `.env` | KServe : service sur Kubernetes, montée en charge, déploiements progressifs | points de terminaison gérés (en ligne ou par lots), répartition du trafic entre versions |
| Surveillance | à la main : journal des requêtes, `/stats`, `python -m maintai.drift` | métriques du cluster (Prometheus, Grafana), à configurer | Azure Monitor et surveillance des modèles (dérive) intégrés |
| Quand ça vaut la complexité | une petite équipe, un modèle, une machine : notre cas | plusieurs équipes, beaucoup de modèles, une infrastructure Kubernetes déjà en place | une organisation déjà sur Azure, qui veut un service géré plutôt qu'administrer des serveurs |

Pour MaintAI aujourd'hui, que recommandez-vous, et à partir de quand changeriez-vous d'avis ?

Notre chaîne (MLflow, DVC, Docker, GitHub Actions) : un seul modèle léger, une API sur un PC, une équipe de quatre ; elle est gratuite, et tout ce qui compte est déjà couvert (tests à chaque push, image testée, retour arrière en une ligne, dérive détectée). Je changerais d'avis si MaintAI devait servir de nombreux sites ou beaucoup de requêtes (montée en charge, plusieurs machines), réentraîner régulièrement plusieurs modèles, ou si l'entreprise utilisait déjà Kubernetes (Kubeflow) ou Azure (Azure ML).

## 6. Décision : l'ADR 006

Dans `docs/adr/006-deploiement.md` : comment l'image et le modèle arrivent sur le PC de déploiement, et comment revenir en arrière. Résumez en deux phrases :

L'image, testée et construite par la CI pour chaque tag `v*`, est téléchargée depuis ghcr.io par `docker compose up -d`, et le modèle arrive à part : l'artefact `maintai-modele` du même run, copié à côté de `compose.yaml`. Revenir en arrière consiste à remettre l'ancien tag dans la ligne `MAINTAI_IMAGE` du `.env` puis relancer `docker compose up -d`, en quelques secondes, sans Git ni reconstruction.

## 7. Questions de compréhension

1. Intégration continue : que vérifie-t-elle, et que ne vérifie-t-elle pas ?
   Sur une machine neuve, à chaque push sur `main` et chaque pull request : que le projet s'installe, que le style est respecté (`ruff`), que les données et le modèle se produisent, que les 50 tests passent et que l'image Docker se construit. Elle ne vérifie pas ce que les tests ne couvrent pas, ni la qualité du modèle sur les données réelles, ni le déploiement, ni le comportement en production (dérive, charge, réseau).
2. Pourquoi l'image n'est-elle publiée que pour un tag `v*`, et pas à chaque push ?
   Un tag marque une version choisie, testée et nommée (`v0.5.0`) : c'est elle qu'on déploie et vers laquelle on peut revenir. Publier à chaque push remplirait le registre d'images sans nom stable et rendrait impossible de savoir quelle version tourne.
3. Le mot de passe de ghcr.io n'apparaît nulle part dans `ci.yml`. D'où vient-il ?
   Du jeton `secrets.GITHUB_TOKEN`, créé automatiquement par GitHub pour chaque run, valable le temps du run, avec les seuls droits déclarés dans `permissions` (`packages: write`).
4. `/health` répond `ok` mais les prédictions sont fausses. Lequel des trois niveaux de surveillance peut le voir ?
   Le troisième, le modèle : le journal des prédictions et `python -m maintai.drift`, qui montrent que les entrées ne ressemblent plus aux données d'entraînement. `/health` (le service) et le journal ou `/stats` (les requêtes) restent au vert.

## 8. Le rendu Git

- Lien de la pull request : https://github.com/wennbm06-afk/WennTP7/pull/2 (sprints 1 et 2), puis https://github.com/wennbm06-afk/WennTP7/pull/3 (v0.5.1, compte rendu, ADR 006)
- La CI est verte sur la pull request : oui
- Le tag `tp7` existe sur GitHub : oui
- `git status` avant le commit : `.env`, `models/`, `logs/` ou `data/*.csv` apparaissaient-ils ? non (exclus par le `.gitignore`)

## 9. Ce qui reste flou

- **Quand réentraîner ?** `drift` signale une dérive au-delà de 0,5 écart-type, mais je ne sais pas à partir de quel écart, ni pendant combien de temps, il faut réentraîner plutôt que vérifier les capteurs. Et comme `drift` lit tout le journal, une hausse récente est diluée par les anciens relevés : il faudrait une fenêtre sur les derniers relevés.
- **Le lien image ↔ modèle.** L'image vient du run du tag, mais le modèle est copié à la main depuis l'artefact (qui expire) : rien n'empêche de lancer une image avec le modèle d'un autre run. Faut-il mettre le modèle dans l'image, ou le versionner avec DVC ?
- **Le retour arrière sans coupure.** `docker compose up -d` recrée le conteneur : l'API est indisponible quelques secondes. Je ne vois pas encore comment faire une bascule sans interruption sur une seule machine.

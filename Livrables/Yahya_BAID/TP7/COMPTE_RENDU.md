# Compte rendu · TP7 : intégration continue, surveillance et déploiement

**Groupe :** G2  ·  **Membres :** Yahya Baid  ·  **Date :** 03/12/2026, 11 h 05

> Dépôt : https://github.com/yahyaLago/repo-test-s9
> Le projet est dans `TP/TP7`. Le workflow est à la racine.

---

## 1. Mise en place (dans `TP/TP7`)

Où se trouve votre fichier `ci.yml` dans le dépôt (chemin complet depuis la racine) ?

`.github/workflows/ci.yml`

Les commandes du pipeline partent de `TP/TP7` (`working-directory: TP/TP7`).

Dernière ligne de `python -m pytest` sur mon PC, avec le code des sprints 1 et 2 déjà en place :

```
50 passed, 4 warnings in 133.48s (0:02:13)
```

`ruff check maintai tests ui` : `All checks passed!`

Le polycopié annonce 8 failed et 42 passed juste après la copie du starter (3 tests de `tests/test_ci.py`, 5 tests de `tests/test_monitoring.py`). Ici le fichier `ci.yml` et la surveillance étaient déjà écrits, donc les 50 tests passent.

## 2. Sprint 1 : le fichier ci.yml

Votre fichier `ci.yml` (les deux jobs) :

```yaml
name: ci

on:
  push:
    branches: [main]
    tags: ["v*"]
  pull_request:

defaults:
  run:
    working-directory: TP/TP7

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: "3.11"
          cache: pip
          cache-dependency-path: TP/TP7/requirements.txt
      - run: pip install -r requirements.txt
      - run: pip install -e .
      - run: ruff check maintai tests ui
      - run: python -m maintai.dataset
      - run: python -m maintai.train
      - run: python -m pytest
      - uses: actions/upload-artifact@v6
        with:
          name: maintai-modele
          path: |
            TP/TP7/models/
            TP/TP7/data/sensors.csv

  image:
    needs: test
    runs-on: ubuntu-latest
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
          echo "Image publiée : $IMAGE"
```

Le run utile, après le rangement dans `TP/TP7` (push sur `main`, commit `a9e8993`) :

| Question | Réponse |
|---|---|
| lien du run (onglet Actions) | https://github.com/yahyaLago/repo-test-s9/actions/runs/47086409191 |
| durée | 2 min 39 s (10:28:36 → 10:31:15 UTC). Job `test` : 1 min 34 s. Job `image` : 59 s. |
| étape en échec | Aucune. `pytest` est vert. |
| étapes et job « skipped » | L'étape **Publier l'image (tags v* seulement)** est `skipped`. Le job `image` n'est pas sauté : `docker build` a réussi. |
| tests en échec (journal de l'étape rouge) | Aucun. Il n'y a pas d'étape rouge. |

Premier run, encore avec les fichiers à la racine (commit `3b8a8ee`) : https://github.com/yahyaLago/repo-test-s9/actions/runs/47080437251, vert aussi, 2 min 24 s (09:52:54 → 09:55:18 UTC). Même chose : `pytest` vert, publication `skipped`.

**Piège.** Avec `ci.yml` resté dans `TP/TP7/.github/workflows/`, que montre l'onglet Actions ? Pourquoi ?

Rien. Aucun run ne démarre. GitHub ne lit les workflows que dans `.github/workflows/` à la racine du dépôt.

Pourquoi ne faut-il pas fusionner une pull request rouge ?

Parce que `main` doit toujours passer les tests. Fusionner du rouge met du code cassé dans `main`. Un tag posé ensuite publierait une image qui n'a pas passé les tests.

Au sprint 1 seul, le polycopié attend un run rouge : `python -m pytest` échoue sur les 5 tests de `tests/test_monitoring.py`, l'envoi de l'artefact est sauté, et le job `image` est sauté à cause de `needs: test`. Ce commit intermédiaire n'est pas dans le dépôt : les deux sprints de code ont été envoyés ensemble, donc les deux runs sont verts.

## 3. Sprint 2 : surveiller

Le code est en place :

- `maintai/api/main.py` : `time.perf_counter()` autour de `await call_next(request)`, puis `logger.info("%s %s %d %.1f ms", méthode, chemin, code, durée)` et `stats.record`.
- dans `predict` : `log_prediction(...)`.
- `maintai/drift.py` : `mean_shift` = `|moyenne(current) - moyenne(reference)| / écart-type(reference)`.

`python -m pytest` : **50 passed**. Le run GitHub ci-dessus est vert.

Les essais Docker sur le PC (`simulate`, `drift`, `GET /stats`, `docker compose logs api`) n'ont pas été lancés dans cette séance. Je ne colle pas de fausse sortie.

Trois lignes de `docker compose logs api` :

```
non réalisées
```

Réponse de `GET /stats` après vos essais :

```
non réalisée
```

| Relevés envoyés | Commande | Sortie de `python -m maintai.drift` (variable, écart) | Code de sortie |
|---|---|---|---|
| normaux | `simulate --key ...` | non réalisée | |
| puis plus chauds | `simulate --key ... --hotter 15 --seed 2` | non réalisée | |

Le run de la pull request après le sprint 2 : lien, durée, résultat.

Il n'y a pas de pull request. Le code est déjà sur `main`. Le run vert est https://github.com/yahyaLago/repo-test-s9/actions/runs/47086409191 (2 min 39 s, succès).

## 4. Sprint 3 : publier et déployer

Le tag `v0.5.0` est poussé sur https://github.com/yahyaLago/repo-test-s9. Le premier run du tag a échoué : les couches partaient, puis ghcr.io répondait `denied`. La commande `docker build` du fichier `ci.yml` porte maintenant le label `org.opencontainers.image.source`. Le run suivant est vert :

https://github.com/yahyaLago/repo-test-s9/actions/runs/47093923324

Dernière ligne de l'étape « Publier l'image » :

```
Image publiée : ghcr.io/yahyalago/maintai:v0.5.0
```

Sur un push de `main`, cette étape reste `skipped`. Elle ne tourne que si `github.ref` commence par `refs/tags/v`.

L'artefact `maintai-modele.zip` est décompressé dans `C:\Users\YOGA\maintai-prod`, à côté de `compose.yaml` (`models/` et `data/sensors.csv`). Le `.env` de ce dossier indique `MAINTAI_IMAGE=ghcr.io/yahyalago/maintai:v0.5.0`. Le paquet sur ghcr.io est encore privé : pour le rendre public, il faut aller sur le profil GitHub, onglet Packages, puis « Change visibility ».

Les conteneurs tournent sur ce PC. `GET /health` répond `{"status":"ok","model_loaded":true}`. Il n'y a pas eu d'appel depuis un autre PC, ni de dérive dans le conteneur, ni de passage en 0.5.1, ni de retour arrière.

| Essai, depuis un **autre** PC | Adresse utilisée | Réponse |
|---|---|---|
| `GET /health` | `http://127.0.0.1:8000/health` (ce PC, pas un autre) | `{"status":"ok","model_loaded":true}` |
| l'interface Streamlit | `http://127.0.0.1:8501` | conteneur démarré, port 8501 publié ; pas ouvert depuis un autre PC |
| `simulate --url ... --hotter 15` | | non réalisée |

Pourquoi l'écart de `temperature_c` est-il plus grand sur le PC de déploiement qu'au sprint 2, pour des relevés aussi chauds ?

Au sprint 2, le journal contiendrait d'abord 50 relevés normaux, puis 50 relevés à +15 °C : la moyenne des 100 relevés ne serait décalée que d'environ +7,5 °C. Sur le PC de déploiement, le journal est neuf et ne contiendrait que les relevés chauds : le décalage serait d'environ +15 °C, donc l'écart en écarts-types serait à peu près deux fois plus grand. Ces deux essais n'ont pas été mesurés ici.

Mise à jour puis retour arrière :

| Étape | Valeur de `MAINTAI_IMAGE` | Version affichée dans `/docs` | Durée |
|---|---|---|---|
| version 1 | `ghcr.io/yahyalago/maintai:v0.5.0` | 0.5.0 (`/openapi.json`) | conteneurs démarrés sur ce PC |
| version 2 | tag `v0.5.1` non posé | | |
| retour arrière | non réalisé | | |

Que faut-il sur le PC de déploiement ? Qu'est-ce qui n'y est **pas** ?

Il faut Docker, `deploy/compose.yaml`, un `.env` écrit à la main (`MAINTAI_IMAGE` et la clé), et l'artefact `maintai-modele` dézippé (`models/` et `data/` à côté du compose). Il n'y a pas Python, pas le code source, pas Git, pas les tests, et pas de `docker build` : l'image est tirée du registre.

## 5. Comparaison : MLflow + Docker + GitHub Actions, Kubeflow, Azure ML

| Critère | Notre chaîne (MLflow, DVC, Docker, Actions) | Kubeflow | Azure ML |
|---|---|---|---|
| Où ça tourne | PC du groupe, machine Linux de GitHub Actions, n'importe quel PC avec Docker | Cluster Kubernetes | Cloud Azure, dans un espace de travail Azure ML |
| Ce qu'il faut installer ou payer | Outils libres. GitHub suffit pour un dépôt public. | Kubernetes et Kubeflow à installer et à administrer. On paie les machines du cluster. | Abonnement Azure, facturé à l'usage (calcul, stockage, points de terminaison). |
| Suivi des expériences | MLflow (paramètres, métriques, modèle). DVC pour les données. | Kubeflow Pipelines et les artefacts du pipeline. Katib pour les hyperparamètres. | Suivi intégré des jobs, métriques et modèles. Compatible avec MLflow. |
| Pipeline d'entraînement planifié | À la main, ou une tâche planifiée GitHub Actions. | Kubeflow Pipelines, avec des récurrences. | Pipelines Azure ML, avec des planifications. |
| Mise en service du modèle | Image Docker. Publication sur ghcr.io seulement pour un tag `v*`. `docker compose` sur un PC. | KServe sur Kubernetes. | Points de terminaison en ligne ou batch, gérés par Azure. |
| Surveillance | `/health`, `/stats`, journal, `python -m maintai.drift`, écrits dans le projet. | À ajouter (Prometheus, Grafana, outil de dérive). | Azure Monitor, Application Insights, surveillance de modèle. |
| Quand ça vaut la complexité | Un modèle, une petite équipe, peu de trafic. C'est le cas de MaintAI. | Beaucoup de modèles et d'entraînements, et une équipe qui sait tenir Kubernetes. | L'entreprise est déjà sur Azure et veut un service géré, sans administrer un cluster. |

Pour MaintAI aujourd'hui, que recommandez-vous, et à partir de quand changeriez-vous d'avis ?

Je garde cette chaîne. Un seul modèle, pas de budget cloud, et le tag `v*` donne déjà une version testée et un retour arrière par une ligne du `.env`. Je changerais si MaintAI devait servir beaucoup de sites en continu, réentraîner plusieurs modèles tout seul, ou si l'entreprise était déjà sur Azure. Kubeflow seulement si une équipe sait déjà faire tourner Kubernetes.

## 6. Décision : l'ADR 006

Dans `docs/adr/006-deploiement.md` : comment l'image et le modèle arrivent sur le PC de déploiement, et comment revenir en arrière. Résumez en deux phrases :

L'image est construite par GitHub Actions et n'est publiée sur ghcr.io que pour un tag `v*`, après des tests verts. Le modèle arrive à part, par l'artefact `maintai-modele`. Pour revenir en arrière, on remet l'ancien tag dans `MAINTAI_IMAGE` et on relance `docker compose up -d`. Le tag `v0.5.0` est publié : `ghcr.io/yahyalago/maintai:v0.5.0`.

## 7. Questions de compréhension

1. Intégration continue : que vérifie-t-elle, et que ne vérifie-t-elle pas ?
   Elle vérifie, sur une machine neuve, que le projet s'installe, que le style passe (`ruff`), que les données et le modèle se produisent, que les tests passent et que l'image se construit. Elle ne vérifie pas la qualité réelle des prédictions en service, ni la dérive des relevés reçus, ni le déploiement chez un camarade.
2. Pourquoi l'image n'est-elle publiée que pour un tag `v*`, et pas à chaque push ?
   Un tag est une décision de livrer une version nommée. Chaque image du registre correspond alors à un commit testé, et on peut revenir à la précédente. Un push sur `main` construit l'image pour prouver que le Dockerfile marche, puis saute `docker push`. Le tag `v0.5.0` a publié `ghcr.io/yahyalago/maintai:v0.5.0`.
3. Le mot de passe de ghcr.io n'apparaît nulle part dans `ci.yml`. D'où vient-il ?
   Il vient de `secrets.GITHUB_TOKEN`, créé par GitHub pour le run et jeté à la fin. `permissions: packages: write` l'autorise à publier. Il n'est utilisé que si l'étape n'est pas sautée.
4. `/health` répond `ok` mais les prédictions sont fausses. Lequel des trois niveaux de surveillance peut le voir ?
   Le troisième : le journal des prédictions et `python -m maintai.drift`. `/health` dit seulement que le service répond. `/stats` voit les codes et les durées, pas le décalage des températures.

## 8. Le rendu Git

- Lien de la pull request : aucun. `main` et la branche `tp7` pointaient le même commit `a9e8993`.
- La CI est verte sur la pull request : il n'y a pas de pull request. La CI est verte sur les envois vers `main` (runs 47080437251 et 47086409191).
- Le tag `tp7` existe sur GitHub : non. `tp7` est une branche, pas un tag. Le tag `v0.5.0` existe, sur le dépôt `repo-test-s9`.
- `git status` avant le commit : `.env`, `models/`, `logs/` ou `data/*.csv` apparaissaient-ils ? Non. Ils sont dans `.gitignore`.

## 9. Ce qui reste flou

L'image `ghcr.io/yahyalago/maintai:v0.5.0` est publiée, mais elle est encore privée. Il reste à la rendre publique, à l'ouvrir depuis le PC d'un camarade, à voir la dérive dans le conteneur, et à faire le retour arrière de 0.5.1 vers 0.5.0.

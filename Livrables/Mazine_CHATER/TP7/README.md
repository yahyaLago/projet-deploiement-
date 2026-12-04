# MaintAI — TP7

Le TP7 ajoute trois choses au projet :

- **l'intégration continue** : GitHub installe, vérifie le style, entraîne,
  teste et construit l'image à chaque push ;
- **la surveillance** : l'API journalise chaque requête, expose des compteurs
  et écrit chaque prédiction, ce qui permet de détecter une dérive des données ;
- **le déploiement** : un tag `v*` publie l'image sur ghcr.io, et n'importe quel
  PC équipé de Docker peut la lancer avec l'artefact du modèle.

## Installation

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

## Données, modèle, API

```bash
python -m maintai.dataset          # écrit data/sensors.csv
python -m maintai.train            # écrit models/model.joblib et les métriques
uvicorn maintai.api.main:app --reload --env-file .env
```

- API : <http://localhost:8000/docs>
- Interface Streamlit : `python -m streamlit run ui/app.py` (<http://localhost:8501>)

## Intégration continue

Le fichier est à la **racine du dépôt** : `.github/workflows/ci.yml`.
GitHub ne lit un workflow que là.

| Événement | Ce qui tourne |
|---|---|
| push sur `main`, pull request | job `test` : installation, ruff, données, entraînement, pytest ; puis job `image` : `docker build` et test de fumée |
| tag `v*` | en plus : publication de l'image sur `ghcr.io/<compte>/maintai:<tag>` |

Le job `image` a `needs: test` : aucune image n'est construite si les tests
sont rouges. La publication est conditionnée par
`if: startsWith(github.ref, 'refs/tags/v')`, donc un simple push ne publie
rien. Le mot de passe de ghcr.io est `secrets.GITHUB_TOKEN`, fourni par
GitHub : il n'est écrit nulle part dans le fichier.

Le modèle produit par le job `test` est gardé comme artefact `maintai-modele`
(`models/` et `data/sensors.csv`), téléchargeable depuis la page du run.

Le job `image` télécharge cet artefact, lance l'image, attend `/health`,
vérifie `model_loaded: true` et envoie une prédiction : un `Dockerfile` qui se
construit mais dont la commande de démarrage est fausse est attrapé ici, pas
par `pytest` (exercice 5).

## Surveiller

```bash
curl http://localhost:8000/stats        # requêtes, erreurs 5xx, moyenne et maximum
curl http://localhost:8000/health       # status, model_loaded, version de l'image
python -m maintai.simulate --key <clé>                     # 50 relevés normaux
python -m maintai.drift
python -m maintai.simulate --key <clé> --hotter 15 --seed 2  # 50 relevés, +15 °C
python -m maintai.drift --last 50        # seulement la fin du journal
docker compose logs api                 # une ligne par requête
```

`drift` compare la moyenne des relevés reçus à celle de l'entraînement, en
écarts-types. Au-delà de 0,5, il affiche `DÉRIVE` et renvoie le code de sortie
1 ; sinon 0. En dessous de 30 relevés, il refuse de conclure.

`--last N` ne compare que les N derniers relevés. Utile quand le journal
s'accumule : 40 relevés chauds noyés dans 240 donnent un écart de 0,21 (pas
d'alerte), les mêmes 40 seuls donnent 1,53 (alerte). Le journal est un
historique, pas une fenêtre : c'est à la commande de choisir.

## Déployer sur une autre machine

L'image publiée par ce livrable est `ghcr.io/mazhine/maintai:v0.5.0` : elle est
publique, donc `docker pull` fonctionne sans identifiant. Le paquet
`ghcr.io/yahyalago/maintai` du dépôt, lui, appartient à un autre dépôt de Yahya
et ne peut pas être écrit par le `GITHUB_TOKEN` de celui-ci (voir
`CR_TP7_Mazine_CHATER.md`, section 4).

Sur la machine de déploiement, il faut Docker, un dossier `deploy/`, un `.env`
et l'artefact `maintai-modele` dézippé à côté :

```bash
xcopy /E /I deploy %USERPROFILE%\maintai-prod
cd %USERPROFILE%\maintai-prod
copy .env.example .env      # puis MAINTAI_IMAGE et la clé
docker compose up -d
ipconfig                    # l'IPv4 de la carte Wi-Fi
```

L'artefact contient **tout** le dossier `models/` : le `.joblib` et
`model_info.json`. Avec le seul `.joblib`, l'API démarre mais `/health` répond
`model_loaded: false` et chaque prédiction renvoie 503.

Depuis un autre PC : `http://<IP>:8000/health`, `http://<IP>:8501`.

**Changer de version ou revenir en arrière** : modifier `MAINTAI_IMAGE` dans
`.env` (`...:v0.5.1` puis `...:v0.5.0`), puis `docker compose up -d`. Aucun
code n'est présent sur cette machine : seule l'image change.

## Tests

```bash
pytest        # 52 tests
```

Les tests de `test_ci.py` ne lancent pas GitHub : ils vérifient le workflow
(chemin, déclencheurs, ordre des jobs, condition de publication, compose de
déploiement). Ceux de `test_monitoring.py` vérifient le journal, les compteurs,
le maximum de durée et la dérive (dont la fenêtre `--last`).

## Organisation

```
maintai/
  monitoring.py       journal des requêtes, compteurs, journal des prédictions
  drift.py            détection de dérive (python -m maintai.drift [--last N])
  simulate.py         envoi de relevés à l'API (python -m maintai.simulate)
  ...                 code des TP précédents
deploy/               compose.yaml et .env.example de la machine de déploiement
.github/workflows/    ci.yml, à la racine du dépôt
docs/adr/             000 (modèle), 005 (image), 006 (déploiement)
exos/                 exercices de la séance 9 (variantes de CI, incident, formules)
EXERCICES.md          prédictions, sorties et explications des 8 exercices
```

Les choix techniques sont expliqués dans `DOCUMENTATION.md`.

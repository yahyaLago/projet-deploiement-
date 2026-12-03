# ADR 006 : déployer MaintAI par une image publiée et un modèle livré à part

Date : 03/12/2026 · Auteur : Yahya Baid · Groupe : G2

## Contexte
Jusqu'au TP6, l'image Docker n'existait que sur le PC qui l'avait construite. Rien ne prouvait qu'elle avait passé les tests, et un camarade ne pouvait pas la lancer sans Python ni le code source. Le chef de projet veut une version en service déjà testée, remplaçable par la précédente en une minute.

## Options étudiées
1. **Reconstruire sur le PC de déploiement** (`git clone`, puis `docker compose up --build`) : pas de registre à gérer. Il faut Git, le code et un build sur la machine de production, et rien ne garantit que l'image correspond à une version dont les tests sont verts.
2. **Transférer l'image en fichier** (`docker save` / `docker load`) : pas de compte en ligne. Le transfert est manuel, les versions se mélangent, et le retour arrière est lent.
3. **Image construite par GitHub Actions et publiée sur ghcr.io uniquement pour un tag `v*`, modèle livré par l'artefact `maintai-modele` du même run** : seule une version testée est publiée. Le PC de déploiement n'a besoin que de Docker, de `compose.yaml`, d'un `.env` et du modèle. Inconvénient : il faut GitHub, Internet, et rendre le paquet visible.

## Décision
Option 3. `docker compose up -d` tire l'image indiquée par `MAINTAI_IMAGE` dans le `.env`. Les images publiées sont `ghcr.io/yahyalago/maintai:v0.5.0` et `ghcr.io/yahyalago/maintai:v0.5.1`. Le dossier de déploiement est `C:\Users\YOGA\maintai-prod` : `models/` et `data/sensors.csv` viennent de l'artefact `maintai-modele`, dézippé à côté de `compose.yaml`. La version en service est `v0.5.1`. Le premier tirage de cette image a pris 254 s. Pour revenir en arrière, on remet `ghcr.io/yahyalago/maintai:v0.5.0` dans `MAINTAI_IMAGE` et on relance `docker compose up -d`. Le paquet est encore privé.

## Conséquences
- Ce que ça facilite : le même déploiement sur n'importe quel PC qui a Docker ; une image = un tag Git ; la mise à jour et le retour arrière tiennent en une ligne du `.env`.
- Ce que ça coûte : un registre à rendre public, le droit `packages: write`, et un tag à poser pour chaque mise en service. Le modèle n'est pas dans l'image : il faut le bon artefact, sinon `/health` répond `"model_loaded": false`.
- À surveiller : `/health` et `/stats`, le journal (`docker compose logs api`), et `python -m maintai.drift` dans le conteneur. Toujours un tag précis, jamais `latest`.

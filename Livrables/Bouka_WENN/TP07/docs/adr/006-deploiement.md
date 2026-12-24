# ADR 006 : déployer MaintAI depuis une image publiée sur ghcr.io

Date : 03/12/2026 · Auteurs : BOUKA Wenn

## Contexte
Le chef de projet exige que la version en service soit une version testée, et qu'on puisse la remplacer par la précédente en une minute. Le PC de déploiement n'a ni Python ni le code source : seulement Docker.

## Options étudiées
1. **Construire l'image sur le PC de déploiement** (`git clone` puis `docker compose up --build`) : simple, sans registre. Mais il faut le code, Git et le temps de construction sur ce PC ; l'image qui tourne n'est pas celle que la CI a testée, et revenir en arrière impose de reconstruire une ancienne version.
2. **Image publiée par la CI sur ghcr.io, modèle fourni à part** : pour chaque tag `v*`, GitHub Actions teste le code, construit l'image et la publie (`ghcr.io/wennbm06-afk/maintai:v0.5.0`). Le modèle et les données sont l'artefact `maintai-modele` du même run, montés en volume. Il faut un registre accessible et un artefact à copier à la main.
3. **Plateforme gérée** (Azure ML, Kubeflow sur Kubernetes) : déploiement, montée en charge et surveillance intégrés, mais un cluster ou un abonnement cloud, et une complexité hors de proportion pour une API sur un seul PC.

## Décision
Option 2. Sur le PC de déploiement, un dossier contient seulement `compose.yaml`, un `.env` écrit à la main (`MAINTAI_IMAGE`, la clé API) et les dossiers `models/` et `data/` de l'artefact ; `docker compose up -d` télécharge l'image. La version en service est la ligne `MAINTAI_IMAGE` du `.env` : c'est exactement l'image construite et testée par le run du tag.

**Retour arrière** : remettre l'ancien tag dans `.env` (`MAINTAI_IMAGE=ghcr.io/wennbm06-afk/maintai:v0.5.0`), puis `docker compose up -d`. L'ancienne image est encore dans le registre (et souvent en cache sur le PC) : le retour prend quelques secondes, sans Git ni reconstruction.

## Conséquences
- Facilite : un déploiement reproductible et rapide ; une version en service identifiable (le tag) ; un retour arrière en une ligne ; aucun secret dans `ci.yml` (le jeton `GITHUB_TOKEN` du run publie l'image).
- Coûte : l'image doit être publique sur ghcr.io (ou le PC doit se connecter au registre) ; le modèle n'est pas dans l'image, il faut copier l'artefact à la main et garder la correspondance image ↔ modèle (même run) ; l'artefact expire après la durée de rétention de GitHub ; le `.env` contient la clé et ne passe jamais par Git.
- À surveiller : `/health` (`model_loaded`), le journal des requêtes, `/stats` et `python -m maintai.drift` dans le conteneur ; un relevé qui dérive impose de vérifier les capteurs puis de réentraîner, ce qui produit un nouveau tag.

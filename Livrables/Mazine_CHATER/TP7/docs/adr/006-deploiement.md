# ADR 006 — Déploiement par image et retour arrière

## Contexte

L'image du TP6 n'existait que sur le PC qui l'avait construite. Pour mettre
MaintAI en service chez un camarade, il fallait copier le code, installer
Python et les bibliothèques, puis entraîner le modèle. Et si la nouvelle
version posait problème, revenir en arrière demandait de tout refaire.

## Décision

- Un tag `v*` fait publier l'image sur `ghcr.io/<compte>/maintai:<tag>` par
  GitHub Actions.
- La machine de déploiement ne reçoit que `deploy/compose.yaml`,
  `deploy/.env.example` et l'artefact `maintai-modele` du run (modèle et
  données).
- La version en service est la variable `MAINTAI_IMAGE` du `.env`.
- Le retour arrière consiste à remettre le tag précédent dans `.env` et à
  relancer `docker compose up -d`.

## Pourquoi

- **Une seule chose à installer** : Docker. Ni Python, ni dépendances, ni code.
- **La version est explicite** : elle est écrite dans un fichier lisible, pas
  déduite de l'état d'un dossier.
- **Le retour arrière est court** : l'image précédente est déjà construite et
  testée ; il suffit de la relancer.
- **Le modèle reste séparé** : il peut être remplacé sans reconstruire l'image,
  et il est produit par le même run que les tests, donc cohérent avec le code.

## Conséquences

- Le paquet ghcr.io doit être public, sinon la machine de déploiement ne peut
  pas le télécharger.
- Le nom du paquet doit être libre **pour le dépôt qui publie**. Ici,
  `ghcr.io/yahyalago/maintai` appartient déjà à un autre dépôt de Yahya :
  le `GITHUB_TOKEN` du workflow reçoit `permission_denied: write_package`.
  L'image est donc publiée sous `ghcr.io/mazhine/maintai:v0.5.0`, rendue
  publique et tirée sans identifiant.
- Chaque version déployée doit être taguée : un `docker compose up` avec un tag
  non publié échoue.
- L'artefact du modèle doit être téléchargé depuis la page du run et dézippé à
  côté du `compose.yaml`, sinon `/health` répond `model_loaded: false`.
- Le `.env` contient la clé API : il est ignoré par Git et par `.dockerignore`.
- Les journaux sont dans un volume (`./logs`) : ils survivent au conteneur mais
  ne sont pas sauvegardés.

## Alternatives écartées

- **Copier le code et installer Python sur la machine** : lent, fragile, et
  dépend de la version de Python installée.
- **Construire l'image sur la machine de déploiement** : il faudrait le code
  source et une connexion pour les dépendances ; ce n'est plus un déploiement.
- **Publier à chaque push sur `main`** : le registre se remplit de versions
  intermédiaires et le retour arrière devient ambigu.
- **Mettre le modèle dans l'image** : image lourde, à reconstruire à chaque
  réentraînement.

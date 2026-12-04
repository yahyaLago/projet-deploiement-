# Documentation — TP7

## Trois garanties demandées

Le chef de projet veut savoir trois choses :

1. le code qui arrive demain passera-t-il encore les tests ?
2. voit-on quand les relevés des machines ne ressemblent plus à l'entraînement ?
3. peut-on remplacer la version en service par la précédente en une minute ?

Le TP7 répond avec l'intégration continue, la surveillance et le déploiement
par image.

## 1. Intégration continue

### Le principe

À chaque push et à chaque pull request, GitHub loue une machine Linux neuve.
Rien n'y est installé : elle rejoue exactement les commandes du projet. Si une
étape échoue, le run est rouge et la pull request ne doit pas être fusionnée.

### Ce que fait le pipeline

| Étape | Commande | Ce qu'elle attrape |
|---|---|---|
| installation | `pip install -r requirements.txt` puis `pip install -e .` | une dépendance oubliée dans les requirements |
| style | `ruff check maintai tests ui` | import inutile, variable morte, ligne trop longue |
| données et modèle | `python -m maintai.dataset`, `python -m maintai.train` | un entraînement cassé |
| tests | `pytest` | une régression fonctionnelle |
| image | `docker build` puis test de fumée | un Dockerfile cassé, une image qui ne démarre pas |

### Ce que la CI ne voit pas

- Elle ne teste pas la machine du client : réseau, pare-feu, adresse IP.
- Elle ne vérifie pas que le modèle est *bon*, seulement qu'il s'entraîne.
- Le `docker build` seul ne voit pas une image qui se construit mais qui
  démarre mal : la commande `CMD` est une chaîne que personne n'exécute. D'où
  l'étape de fumée (exercice 5) : elle lance l'image, attend `/health`, exige
  `model_loaded: true` et envoie une prédiction. Coût : une trentaine de
  secondes. Sans elle, un `CMD` faux donne 52 tests verts, un build vert et un
  conteneur qui sort en code 3.
- Elle ne remplace pas la préproduction : deux machines qui communiquent mal
  resteront invisibles.

### Pourquoi l'image n'est publiée que sur un tag

Un push sur `main` produit une image de travail, jetable. Un tag `v0.5.0` est
une décision : « cette version-là est celle qu'on déploie ». Publier à chaque
push remplirait le registre de versions jamais utilisées et rendrait le retour
arrière ambigu. La condition `startsWith(github.ref, 'refs/tags/v')` garde le
build pour tous, la publication pour les versions.

### Le secret

`secrets.GITHUB_TOKEN` est créé par GitHub pour chaque run et expiré à la fin.
Il n'apparaît ni dans le dépôt, ni dans les logs (GitHub le masque). Le job
doit seulement déclarer `permissions: packages: write` pour pouvoir pousser
dans ghcr.io.

## 2. Surveillance

### Trois niveaux

| Niveau | Question | Outil |
|---|---|---|
| service | répond-il ? | `GET /health` |
| requêtes | se passent-elles bien ? | journal + `GET /stats` |
| modèle | les entrées ressemblent-elles à l'entraînement ? | `logs/predictions.jsonl` + `drift` |

`/health` dit seulement que le processus est vivant et que le modèle est
chargé. Il ne dit rien de la qualité des prédictions : un modèle peut répondre
« ok » et se tromper sur tout.

Il porte aussi `version`, la version du code embarqué dans l'image. C'est le
seul moyen de répondre à « quelle version tourne ? » quand deux PC sont en
service, ou après un retour arrière : `0.5.0` et `0.5.2` répondent tous les
deux `status: ok`.

### Le middleware

Chaque requête passe par `log_requests`. Il mesure la durée avec
`time.perf_counter()` autour de `await call_next(request)`, enregistre le code
de retour dans `RequestStats` et écrit une ligne :

```
2026-11-26 10:12:03,481 INFO GET /health 200 0.7 ms
```

Le journal part sur la sortie standard : `docker logs` le récupère sans
configuration. Les compteurs, eux, vivent en mémoire : un redémarrage les
remet à zéro, ce qui est acceptable pour un indicateur de santé courant.

### Le journal des prédictions

`/v1/predict` écrit une ligne JSON par appel : l'heure, les quatre capteurs, la
probabilité et l'alerte. Ce fichier est la matière première de la dérive. Il
est monté dans un volume (`./logs:/app/logs`), sinon il disparaîtrait avec le
conteneur.

### La dérive

Pour chaque variable, on calcule :

```
écart = |moyenne(relevés reçus) - moyenne(entraînement)| / écart-type(entraînement)
```

C'est un écart en écarts-types, donc comparable d'une variable à l'autre. Un
seuil de 0,5 signifie « la moyenne a bougé d'un demi écart-type ». En dessous
de 30 relevés, la moyenne n'est pas fiable : le programme refuse de conclure
plutôt que d'afficher un chiffre trompeur.

La fonction renvoie un code de sortie (0 ou 1) pour être utilisable dans un
script ou une alerte, pas seulement lisible à l'œil.

### Pourquoi la moyenne et le maximum

`/stats` donne la durée **moyenne** ; elle ne montre pas les pics. Une moyenne
de 12 ms peut cacher une requête à 40 ms. `max_latency_ms` les montre, mais un
maximum est un **unique** événement (démarrage à froid, ramasse-miettes) : il
change d'un run à l'autre. Sur 100 prédictions identiques, il vaut 63,8 ms pour
une moyenne de 49,5 — 1,3 fois, pas dix.

Un centile (p95) serait plus juste, mais il oblige à garder **toutes** les
durées, pas seulement une somme et un maximum. C'est un choix de coût : la
mémoire d'une liste de 10 000 durées est dérisoire, mais elle ne survit pas au
redémarrage, comme les compteurs.

### La fenêtre de comparaison

Un journal qui grossit rend l'alarme sourde : 40 relevés chauds noyés dans 240
donnent un écart de 0,21 (aucune alerte), les mêmes 40 seuls donnent 1,53. La
dérive n'est donc pas une propriété du relevé mais du **rapport** entre le
relevé et l'historique. `--last N` laisse choisir la fenêtre : courte pour
répondre à « et maintenant ? », longue pour voir une usure lente. Le seuil bas
de 30 relevés reste la garde-fou : en dessous, aucune fenêtre n'est fiable.

## 3. Déploiement

### L'image

Le tag `v*` construit l'image et la pousse sur ghcr.io. Le nom suit
`ghcr.io/<propriétaire du dépôt>/maintai:<tag>`. Le paquet doit être rendu
public une fois dans les réglages GitHub, sinon la machine de déploiement
reçoit « unauthorized ».

Dans ce dépôt partagé, ce nom est déjà pris : `ghcr.io/yahyalago/maintai` a
été publié depuis un autre dépôt de Yahya (`repo-test-s9`). Un `GITHUB_TOKEN`
ne peut écrire que dans un paquet rattaché à son dépôt, donc l'étape de
publication renvoie `permission_denied: write_package`, et un membre qui n'est
pas administrateur ne peut pas rattacher le paquet. L'image de ce livrable est
donc publiée depuis le compte du membre :
`ghcr.io/mazhine/maintai:v0.5.0`, publique, tirée sans identifiant.

### La machine de déploiement

Elle n'a ni Python, ni le code source : seulement Docker, un `compose.yaml`,
un `.env` et l'artefact `maintai-modele` (le modèle et les données produits
par le même run). Le `compose.yaml` de `deploy/` ne contient pas de `build:` :
il télécharge `${MAINTAI_IMAGE}`.

L'artefact contient tout `models/` : le `.joblib` **et** `model_info.json`.
Avec le seul `.joblib`, le conteneur démarre mais `/health` répond
`model_loaded: false` et `/v1/predict` renvoie 503.

### Le retour arrière

La version en service est une ligne du `.env` :

```dotenv
MAINTAI_IMAGE=ghcr.io/compte/maintai:v0.5.1
```

Revenir en arrière, c'est remettre `v0.5.0` et relancer `docker compose up -d`.
Le temps de bascule est celui du téléchargement de l'image (souvent déjà en
cache) et du redémarrage du conteneur : quelques secondes. Aucun code n'est
recompilé, aucune dépendance n'est réinstallée.

### Ce que ça coûte

- Il faut un registre (ghcr.io) et un compte.
- L'image doit être reconstruite et republiée à chaque version.
- Le modèle reste un artefact séparé : il faut penser à le joindre au run.
- Le retour arrière ne revient pas sur les données déjà écrites dans `logs/`.

## Limites

- L'API tourne sans HTTPS : à placer derrière un reverse proxy.
- Les compteurs sont en mémoire et perdus au redémarrage.
- La dérive compare des moyennes : une dérive de forme (variance, corrélation)
  passerait inaperçue.
- Le déploiement se fait à la main sur un PC ; il n'y a pas d'orchestrateur.

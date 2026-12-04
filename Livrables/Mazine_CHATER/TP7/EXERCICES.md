# Exercices — séance 9

Les huit exercices sont faits dans `Livrables/Mazine_CHATER/TP7`, là où vit le
projet. Le polycopié parle d'une branche `exos` ; ici le dépôt range le travail
par dossiers, donc les fichiers d'exercice sont dans `exos/`, et les
améliorations demandées (fenêtre `--last`, `max_latency_ms`, `version` dans
`/health`) sont dans le code du projet, avec leurs tests.

Chaque exercice suit la même règle : **la prédiction est écrite avant**, puis
la sortie réelle est collée, puis l'écart est expliqué.

| Exercice | Fichiers ajoutés ou modifiés |
|---|---|
| 1 | `exos/variantes/ci_*.yml`, `exos/verifier_variantes.py` |
| 2 | `exos/formule.py` |
| 3 | `maintai/drift.py` (`--last`), `tests/test_monitoring.py` |
| 4 | `maintai/api/schemas.py`, `maintai/api/main.py`, `tests/test_api.py` |
| 5 | `.github/workflows/ci.yml` (étape de fumée) |
| 6 | `maintai/monitoring.py` (`max_latency_ms`), `tests/test_monitoring.py` |
| 7 | rien : trois conteneurs et deux commandes |
| 8 | `exos/incident.jsonl`, `exos/analyse_incident.py` |

---

## Exercice 1 — La CI en panne

**Prédiction (avant d'exécuter).**

| Variante | Ligne fausse | Onglet Actions | Test rouge attendu |
|---|---|---|---|
| A | `working-directory: TP/tp7` | la 1re étape `run` échoue : dossier introuvable | `test_workflow_works_in_the_project_folder` |
| B | `image:` sans `needs: test` | l'image se construit **en même temps** que les tests | `test_image_is_built_only_after_green_tests` |
| C | `if: startsWith(github.ref, 'refs/heads/v')` | tout est vert, la publication est toujours ignorée | `test_image_is_published_only_for_version_tags_without_a_written_password` |
| D | une **tabulation** devant `- run: python -m pytest` | « Invalid workflow file » : le workflow ne démarre pas | tous ceux qui lisent le YAML |

**Sortie réelle** (`python exos/verifier_variantes.py`) :

```
===== ci_A.yml : tel quel =====
FAILED tests/test_ci.py::test_workflow_works_in_the_project_folder - Assertio...
1 failed, 5 passed in 0.37s
----- ci_A.yml : chemin corrigé (Livrables/Mazine_CHATER/TP7) -----
6 passed in 0.53s

===== ci_B.yml : tel quel =====
FAILED tests/test_ci.py::test_workflow_works_in_the_project_folder - Assertio...
FAILED tests/test_ci.py::test_image_is_built_only_after_green_tests - KeyErro...
2 failed, 4 passed in 0.51s
----- ci_B.yml : chemin corrigé (Livrables/Mazine_CHATER/TP7) -----
FAILED tests/test_ci.py::test_image_is_built_only_after_green_tests - KeyErro...
1 failed, 5 passed in 0.40s

===== ci_C.yml : tel quel =====
FAILED tests/test_ci.py::test_workflow_works_in_the_project_folder - Assertio...
FAILED tests/test_ci.py::test_image_is_published_only_for_version_tags_without_a_written_password
2 failed, 4 passed in 0.50s
----- ci_C.yml : chemin corrigé (Livrables/Mazine_CHATER/TP7) -----
FAILED tests/test_ci.py::test_image_is_published_only_for_version_tags_without_a_written_password
1 failed, 5 passed in 0.39s

===== ci_D.yml : tel quel =====
FAILED tests/test_ci.py::test_workflow_runs_on_push_and_pull_request - yaml.s...
FAILED tests/test_ci.py::test_workflow_works_in_the_project_folder - yaml.sca...
FAILED tests/test_ci.py::test_workflow_lints_tests_and_builds_the_image - yam...
FAILED tests/test_ci.py::test_image_is_built_only_after_green_tests - yaml.sc...
FAILED tests/test_ci.py::test_image_is_published_only_for_version_tags_without_a_written_password
5 failed, 1 passed in 0.45s

workflow d'origine restauré
```

**Écart avec la prédiction.** Un seul point : dans **notre** dépôt, le dossier
du projet n'est plus `TP/TP7` mais `Livrables/Mazine_CHATER/TP7`. La variante A
tombe donc aussi sur le test de chemin, et les quatre variantes échouent sur ce
même test « pour la mauvaise raison ». J'ai donc fait une seconde passe en
remplaçant le seul chemin : A redevient vert (son unique erreur **est** le
chemin), B et C ne gardent que leur erreur voulue, D reste cassé. Sans cette
seconde passe, on aurait conclu « les quatre sont fausses » sans voir laquelle
est fausse **comment**.

Détail de D : 5 tests tombent, 1 passe. Le survivant est
`test_deploy_compose_pulls_the_published_image`, le seul qui ne lit pas le
workflow — il ouvre `deploy/compose.yaml`. Un test vert au milieu d'une CI
rouge ne veut donc rien dire sur le fichier qu'on croit tester.

**Les deux erreurs qui laissent la pull request d'apparence normale :**

- **B** : l'image se construit pendant que les tests tournent ; la PR est verte
  si les tests passent, et personne ne remarque que l'image ne dépend plus d'eux.
- **C** : la publication est simplement « skipped » à chaque run. Sur une PR,
  une étape ignorée est normale ; rien ne signale qu'elle sera ignorée aussi le
  jour du tag.

**La plus dangereuse le jour d'un tag `v*` : B.** Avec C, le tag ne publie
rien : le déploiement échoue tout de suite, on le voit, on corrige. Avec B, le
tag publie une image **même si les tests sont rouges** : elle part en
production, et le retour arrière devient la seule issue.

---

## Exercice 2 — Combien de relevés chauds pour l'alarme ?

**Prédiction.** Avec 50 relevés normaux puis k relevés à +15 °C :

```
e(k) = 15k / (10 × (50 + k)) = 1,5k / (50 + k)
```

`e(k) > 0,5` donne `1,5k > 25 + 0,5k`, donc `k > 25` : le plus petit k est
**26**, et k = 25 tombe pile sur 0,500 — pas au-dessus, donc pas d'alarme.

**Sortie réelle** (`python exos/formule.py`) :

```
   k  ecart theorique  alarme (> 0,5)
  10            0.250             non
  20            0.429             non
  24            0.486             non
  25            0.500             non
  26            0.513             oui
  30            0.562             oui
  40            0.667             oui
  50            0.750             oui
 100            1.000             oui

plus petit k qui declenche l'alarme : 26
  e(26) = 0.5132 ; e(25) = 0.5000
```

Mesure par l'API, journal vidé avant chaque essai :

```
--- k = 25 ---
50 relevés envoyés à http://localhost:8000 : 10 alertes
25 relevés envoyés à http://localhost:8000 : 12 alertes
75 relevés reçus, comparés à 5000 relevés d'entraînement
  temperature_c    écart  0.49   ok
  ...
Pas de dérive.
code de sortie = 0

--- k = 26 ---
76 relevés reçus, comparés à 5000 relevés d'entraînement
  temperature_c    écart  0.52   DÉRIVE
Dérive sur : temperature_c. Vérifiez les capteurs, puis réentraînez si besoin.
code de sortie = 1
```

**Écart.** La formule dit 0,500 et 0,513 ; la mesure dit 0,49 et 0,52. Trois
raisons, toutes petites :

- `simulate --n 50` (graine 1) n'a pas exactement la moyenne d'entraînement
  59,8 °C ; l'écart de départ n'est pas nul, il est de 0,05 (voir exercice 3) ;
- les 26 relevés chauds viennent de la graine 2 : leur moyenne n'est pas
  exactement « moyenne normale + 15 » ;
- l'écart-type de référence est calculé sur les 5000 lignes réelles, pas sur le
  10,0 °C arrondi du polycopié.

**Avec 500 relevés normaux** (`python exos/formule.py`) :

```
  k=250 -> 0.500
  k=251 -> 0.501 alarme
  k=500 -> 0.750 alarme
```

Il faut donc **251** relevés chauds au lieu de 26 : dix fois plus. Conclusion :
l'alarme ne dépend pas du nombre de relevés chauds, mais de leur **part** dans
le journal. Un journal qui grossit rend l'alarme de plus en plus sourde — d'où
l'option `--last` de l'exercice 3.

---

## Exercice 3 — Une fenêtre récente

**Prédiction.** 200 normaux + 40 chauds : sans option l'écart doit tomber vers
0,25 (40/240 de relevés chauds), `--last 100` vers 0,6, `--last 50` vers 1,2,
`--last 30` vers 1,5 (que des chauds).

**Sortie réelle** (`python exos/fenetre.py`) :

```
journal : 240 relevés (200 normaux, 40 à +15 °C)
fenêtre      code  écart temperature_c
tout            0  0.21
--last 100      1  0.59
--last 50       1  1.19
--last 30       1  1.53
```

**Écart.** 0,21 au lieu de 0,25 : la série de 200 relevés normaux (graine 1) a
une moyenne légèrement différente de celle des 5000 lignes d'entraînement. Les
trois autres valeurs sont à 0,01 de la prédiction. Le classement est net :

| Fenêtre | Écart | Verdict |
|---|---|---|
| tout le journal (240) | 0,21 | ok |
| 100 derniers | 0,59 | DÉRIVE |
| 50 derniers | 1,19 | DÉRIVE |
| 30 derniers | 1,53 | DÉRIVE |

**Quel N choisir ?** Une machine envoie un relevé par minute. Je prendrais
**N = 60** (la dernière heure) : c'est le plus petit N qui reste au-dessus du
minimum de 30, donc la moyenne porte sur 60 points, et une dérive d'une heure
est vue le lendemain matin.

- **Argument pour une petite fenêtre** : elle répond à « et maintenant ? ».
  Un incident réparé hier ne doit pas maintenir l'alarme aujourd'hui ; avec
  240 relevés, 40 chauds ne suffisent plus à la déclencher.
- **Argument pour une grande fenêtre** : une moyenne sur 30 points est bruitée
  (un capteur qui saute une fois fausse la moyenne), et une dérive lente
  (usure sur un mois) est invisible dans une fenêtre d'une heure.

Le compromis : une fenêtre courte pour l'alerte, et un historique plus long
(ou le MLflow du TP5) pour la tendance.

---

## Exercice 4 — Quelle version tourne ?

**Prédiction.** `tests/test_api.py::test_health` va échouer : il compare la
réponse entière à un dictionnaire littéral, donc un champ de plus le casse.

**Sortie réelle**, avant correction du test :

```
E   AssertionError: assert {'status': 'o...ion': '0.5.0'} == {'status': 'o...loaded': True}
tests/test_api.py:13: AssertionError
1 failed, 3 warnings in 50.77s
```

Après avoir ajouté `version` au schéma et à la route, avec le test réécrit
champ par champ :

```
=== /health de la version 0.5.0 ===
{"status":"ok","model_loaded":true,"version":"0.5.0"}

=== promotion ===
apres promotion : {"status":"ok","model_loaded":true,"version":"0.5.2"}
maintai-prod  maintai:0.5.2  Up 1 second

=== retour arrière ===
apres retour arriere : {"status":"ok","model_loaded":true,"version":"0.5.0"}
maintai-prod  maintai:0.5.0  Up 1 second
```

**Écart.** Aucun sur le test : c'est bien `test_health` qui tombe, et pour la
raison prévue. La promotion et le retour arrière ci-dessus ont été faits avec
deux images construites en local. Depuis, la `0.5.0` a été publiée pour de
vrai sur `ghcr.io/mazhine/maintai:v0.5.0`, puis tirée **sans identifiant** sur
ce PC ; le geste est identique, seule l'origine de l'image change (compte
rendu, section 4).

**Fallait-il changer le test ou renoncer au champ ?** Changer le test. Un test
qui interdit d'**ajouter** un champ transforme chaque évolution en régression ;
il doit vérifier les champs dont il a besoin, pas la liste complète. C'est
aussi ce que fait un client réel : il lit `status` et ignore le reste.

**Renommer `status` aurait-il cassé un client ?** Dans notre dépôt, ni
`web/index.html` ni `ui/app.py` n'appellent `/health` : rien ne casserait
localement. Mais `/health` est une route publique, documentée dans `/docs`, et
c'est la route que lit une supervision (Docker `healthcheck`, Kubernetes
`readinessProbe`, un uptime monitor) : tous cherchent `"status": "ok"`.
Renommer un champ public est une rupture de contrat ; en ajouter un ne l'est
pas. C'est la différence entre les deux gestes.

---

## Exercice 5 — Un test de fumée pour l'image

**Prédiction.** `pytest` reste vert (il n'exécute jamais le `CMD`), le build
aussi, et le conteneur meurt au démarrage.

**Sortie réelle**, avec `maintai.api.main:app` remplacé par
`maintai.main:app` dans le `Dockerfile` :

```
=== 1. on casse la commande de demarrage ===
CMD ["uvicorn", "maintai.main:app", "--host", "0.0.0.0", "--port", "8000"]

=== 2. pytest en local ===
52 passed, 4 warnings in 95.66s

=== 3. docker build ===
sha256:7c8539d6...
code du build = 0

=== 4. docker run ===
maintai-casse  Exited (3) 6 seconds ago
docker : ERROR: Error loading ASGI app. Could not import module "maintai.main".
HTTP 000
```

**Écart.** Aucun, et c'est le problème : 52 tests verts, build vert, service
mort. Le `Dockerfile` a été restauré ensuite (`git status` propre).

**Pourquoi pytest ne voit-il rien ?** Parce qu'il importe
`maintai.api.main` **dans le processus Python**, pas dans le conteneur. Le
`CMD` est une chaîne de caractères que personne n'exécute ; `test_docker.py`
vérifie seulement que la commande contient `0.0.0.0` et `8000`, pas que le
module existe. Le build, lui, ne fait que copier des fichiers : il ne démarre
jamais l'application.

**Deux erreurs qui laisseraient les tests verts et l'image en panne :**

1. un module faux dans le `CMD` (celle qu'on vient de faire) ;
2. un modèle absent : `MAINTAI_MODELS_DIR` pointe vers un dossier non monté,
   ou le volume est oublié. `/health` répond alors `model_loaded: false` et
   `/v1/predict` renvoie 503 — aucune ligne de Python n'est fausse.

**L'étape ajoutée** (`.github/workflows/ci.yml`, job `image`) : elle télécharge
l'artefact `maintai-modele` du job `test`, lance l'image, attend `/health`,
vérifie `model_loaded: true`, envoie une prédiction et vérifie qu'elle contient
`failure_probability`.

**Ce que ça coûte, et est-ce que ça vaut le peine ?** Une trentaine de secondes
par run (le build est déjà fait, il reste le démarrage et deux requêtes). Oui,
parce que c'est la seule vérification qui porte sur ce qu'on livre vraiment :
l'image, et pas le code qu'elle contient.

---

## Exercice 6 — La requête la plus lente

**Prédiction.** Le maximum sera proche de la moyenne : les 100 requêtes sont
identiques (même route, même taille), donc peu de dispersion.

**Sortie réelle**, après `simulate --n 100` :

```
100 relevés envoyés à http://localhost:8000 : 9 alertes
stats : {"requests":101,"errors":0,"mean_latency_ms":49.5,"max_latency_ms":63.8,"by_status":{"200":101}}

--- 3 requêtes les plus lentes dans le journal (duree) ---
  2026-12-03 11:44:10,065 INFO POST /v1/predict 200 63.8 ms
  2026-12-03 11:44:05,970 INFO POST /v1/predict 200 63.6 ms
  2026-12-03 11:44:07,960 INFO POST /v1/predict 200 61.7 ms
```

**Écart.** Prédiction juste : le maximum vaut 1,3 × la moyenne (63,8 contre
49,5), et les trois plus lentes se tiennent en 2 ms. Il n'y a pas de pic
isolé parce que le trafic est parfaitement homogène : 100 fois la même requête.

**Le test ajouté** (`test_stats_keep_the_slowest_request`) : 2 ; 3 ; 40 ; 2,5 ms
→ moyenne 11,9 ms, maximum 40 ms.

**Lequel des deux chiffres montre « parfois c'est lent » ?** Le maximum. La
moyenne de 49,5 ms peut cacher une requête à 63,8 ms ; elle ne dit rien de la
queue de distribution.

**Pourquoi préfère-t-on souvent un p95 ?** Parce que le maximum est un
**unique** événement : un ramasse-miettes, un démarrage à froid, une machine
qui recharge une page. Il change d'un run à l'autre et fait peur sans être
représentatif. Le p95 dit « 95 % des requêtes sont plus rapides que ça » : il
ignore les 5 % d'outliers et reste stable. Pour le calculer il faut **garder
toutes les durées** (une liste, ou un histogramme de classes) : une somme et un
maximum ne suffisent pas. C'est pour ça que `/stats` ne peut pas donner de p95
en l'état.

---

## Exercice 7 — Préproduction, puis production

Le polycopié demande trois PC. Je n'en ai qu'un : la production est un
conteneur sur le port 8000 (l'image publique `v0.5.0` tirée de ghcr), la
préproduction un conteneur sur le port 8001 (image `0.5.2` construite en
local), et le « troisième PC » est la machine hôte, qui interroge les deux par
HTTP — exactement ce que ferait un camarade avec son navigateur.

**Prédiction.** La préproduction révèle surtout ce que la CI ne voit pas : le
modèle absent (503) et l'accès réseau depuis une autre machine.

**Quatre critères mesurables, appliqués :**

| # | Commande | Résultat attendu | Résultat obtenu | Verdict |
|---|---|---|---|---|
| 1 | `curl http://localhost:8001/health` | `ok` + `model_loaded: true` + `version: 0.5.2` | `{"status":"ok","model_loaded":true,"version":"0.5.2"}` | conforme |
| 2 | même relevé sur 8000 et 8001 | même probabilité | `0.9475` et `0.9475` | conforme |
| 3 | `simulate --hotter 15` puis `drift` | dérive détectée | `temperature_c écart 1.52 DÉRIVE` | conforme |
| 4 | `curl http://localhost:8001/stats` | 0 erreur 5xx | `{"requests":43,"errors":0,...,"max_latency_ms":57.0}` | conforme |

Décision : **on promeut** `0.5.2`.

```
apres promotion : {"status":"ok","model_loaded":true,"version":"0.5.2"}
```

**Deux problèmes que la préproduction révèle et que la CI ne voit pas :**

1. **le modèle** : la CI construit l'image sans modèle ; sur un vrai PC, si
   l'artefact n'est pas dézippé au bon endroit, `/health` répond
   `model_loaded: false` et chaque prédiction renvoie 503 ;
2. **le réseau** : la CI est un conteneur seul sur un runner. Chez un
   camarade, il faut le bon port ouvert, la bonne adresse IP, et le pare-feu.
   Rien de tout cela n'existe dans un test.

**La production a-t-elle été interrompue ?** Oui, quelques secondes : j'ai
arrêté le conteneur `0.5.0` avant de démarrer `0.5.2` sur le même port. Un
`docker compose up -d` fait la même chose (il recrée le conteneur). Pour zéro
interruption il faudrait deux répliques derrière un reverse proxy, qui bascule
le trafic — ce n'est plus le même projet.

**Si le passage en production devenait automatique, ce serait quel « CD » ?**
Le **déploiement continu** (*continuous deployment*) : chaque version verte
part en production sans intervention. Aujourd'hui on est en **livraison
continue** (*continuous delivery*) : la CI prépare et publie l'image, mais
c'est un humain qui change `MAINTAI_IMAGE` et relance.

---

## Exercice 8 — Enquête sur un incident

**Les données.** 300 relevés, un toutes les 5 minutes, du 24/11 06:00 au
25/11 06:55. Plainte du lendemain : « beaucoup d'alertes cette nuit ».

**Prédiction (trois explications, avant de regarder) :**

| Hypothèse | Le chiffre qui la confirmerait |
|---|---|
| usure mécanique (roulement) | vibration **et** température montent ensemble |
| capteur de vibration déréglé | vibration monte seule, corrélation ≈ 0 avec les autres capteurs |
| charge plus forte la nuit | `load_pct` monte nettement |

**Sortie réelle** (`python exos/analyse_incident.py`) :

```
variable           jour (n=168)   nuit (n=132)   rapport
temperature_c             60.47          59.90      0.99
vibration_mm_s             2.97           6.20      2.09
load_pct                  58.88          62.33      1.06
runtime_hours           9997.61        9962.05      1.00
failure_probability           0.13           0.42      3.31

part d'alertes : jour 14%, nuit 51%
```

Moyennes heure par heure (extrait) :

```
2026-11-24 18:00   59.85   3.78   50.90   0.17
2026-11-24 19:00   63.79   3.73   55.55   0.17
2026-11-24 20:00   60.29   4.08   67.51   0.33
2026-11-24 21:00   56.42   6.59   66.00   0.50
2026-11-24 22:00   59.81   6.36   60.29   0.58
2026-11-25 04:00   58.48   7.05   55.38   0.67
2026-11-25 06:00   57.12   7.62   65.52   0.67
```

Corrélations sur la nuit :

```
                vibration_mm_s  temperature_c  load_pct
vibration_mm_s            1.00           0.03     -0.05
temperature_c             0.03           1.00     -0.06
load_pct                 -0.05          -0.06      1.00
```

`runtime_hours` : de −19 112 à +19 013 entre deux relevés de 5 minutes,
152 baisses — ce compteur ne se comporte pas comme un compteur d'heures.

Dérive :

```
=== python -m maintai.drift (tout le journal) ===
  temperature_c    écart  0.04   ok
  vibration_mm_s   écart  0.66   DÉRIVE
  load_pct         écart  0.00   ok
  runtime_hours    écart  0.00   ok
(code de sortie 1)

=== python -m maintai.drift --last 60 (les 5 dernières heures) ===
  temperature_c    écart  0.11   ok
  vibration_mm_s   écart  1.75   DÉRIVE
(code de sortie 1)
```

**Lecture.** Les alertes triplent (14 % → 51 %) et la probabilité moyenne passe
de 0,13 à 0,42. Une seule variable a bougé : la vibration, doublée (2,97 →
6,20 mm/s). La température est stable (60,47 → 59,90) et la charge ne bouge
presque pas (+6 %). La hausse commence vers 20 h, s'installe vers 21 h et se
maintient jusqu'au matin : c'est une **rampe**, pas un saut.

**Usure de la machine ou capteur ?**

- **La forme** : une rampe de deux heures puis un plateau. Un capteur qui
  casse donne un saut net ou des zéros ; une usure donne une montée
  progressive. La forme plaide donc pour l'usure… mais un capteur desserré
  peut aussi dériver lentement.
- **Les autres capteurs** : c'est l'argument décisif. Une usure de roulement
  ajoute de la friction, donc de la **chaleur** : la température aurait dû
  monter, au moins de quelques degrés. Elle ne bouge pas (×0,99) et la
  corrélation vibration/température est de 0,03 — aucune signature thermique.
  La charge est stable aussi : ce n'est pas un effort plus grand.

Conclusion : **le capteur de vibration est le premier suspect** (fixation,
calibration, câble). S'il est vérifié et jugé bon, on inspecte le roulement à
l'arrêt suivant, parce qu'une vibration qui double reste un signal d'usure
possible.

**Note de cinq lignes pour la maintenance :**

```
Machine : vibration 2,97 -> 6,20 mm/s entre 20 h et 21 h le 24/11, plateau ensuite.
Température (60,5 -> 59,9 °C) et charge (58,9 -> 62,3 %) inchangées : pas de signature thermique.
Alertes 14 % -> 51 % ; dérive confirmée (0,66 sur le journal, 1,75 sur les 5 dernières heures).
Priorité 1 : contrôler le capteur de vibration (fixation, câble, calibration).
Si le capteur est bon : inspecter le roulement ; réentraîner après réparation.
```

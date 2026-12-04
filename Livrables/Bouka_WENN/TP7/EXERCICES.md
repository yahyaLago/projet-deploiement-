# Exercices · Séance 9 · Intégrer, déployer, surveiller

**Auteur :** Wenn BOUKA · **Groupe :** G1 5IADATA Moulay Youssef · **Date :** 03/12/2026
**Dépôt :** [wennbm06-afk/WennTP7](https://github.com/wennbm06-afk/WennTP7), branche `exos`, dossier `TP/TP7`

Pour chaque exercice : la **prédiction** (écrite avant d'exécuter), la **sortie réelle**, puis l'**écart** expliqué.

| Exercice | Fichiers ajoutés ou modifiés |
|---|---|
| 1 | `exos/variantes/ci_*.yml`, `exos/verifier_variantes.py` ; PR de démonstration n°8 (fermée) |
| 2 | `exos/formule.py` |
| 3 | `maintai/drift.py` (`--last N`), `tests/test_monitoring.py` |
| 4 | `maintai/api/schemas.py`, `maintai/api/main.py` (`version`), `tests/test_api.py`, `maintai/__init__.py` (0.5.2) |
| 5 | `.github/workflows/ci.yml` (test de fumée) ; PR de démonstration n°10 (fermée) |
| 6 | `maintai/monitoring.py` (`max_latency_ms`), `tests/test_monitoring.py` |
| 7 | aucun fichier : deux instances de l'API et quatre commandes |
| 8 | `exos/incident.jsonl`, `exos/analyse_incident.py` |

Après les exercices : `python -m pytest` → **52 passed** (50 + 2 nouveaux tests) ; `ruff check` vert ; run de la branche `exos` vert.

---

## Exercice 1 · La CI en panne

**(a) Prédiction.**

| Variante | Ligne fausse | Ce que montrera l'onglet Actions | Test de `test_ci.py` qui échouera |
|---|---|---|---|
| A | `working-directory: TP/tp7` (minuscule) | job `test` rouge dès la 1re étape `run` : dossier introuvable (Linux distingue les majuscules) ; job `image` skipped | `test_workflow_works_in_the_project_folder` |
| B | `needs: test` supprimé du job `image` | les deux jobs démarrent **en même temps** ; l'image se construit même si les tests sont rouges | `test_image_is_built_only_after_green_tests` |
| C | `if: startsWith(github.ref, 'refs/heads/v')` | tout vert ; mais sur un tag `v*`, l'étape « Publier l'image » est toujours skipped (`github.ref` vaut `refs/tags/v…`) | `test_image_is_published_only_for_version_tags_without_a_written_password` |
| D | une **tabulation** devant `- run: python -m pytest` | « Invalid workflow file » : aucun job ne démarre | tous ceux qui lisent le YAML |

**(b) Sortie réelle** (`python exos/verifier_variantes.py`, qui copie chaque variante à la place de `ci.yml`, lance `tests/test_ci.py`, puis remet l'original) :

```text
===== ci_A.yml =====
FAILED tests/test_ci.py::test_workflow_works_in_the_project_folder - Assertio...
1 failed, 5 passed in 0.04s
===== ci_B.yml =====
FAILED tests/test_ci.py::test_image_is_built_only_after_green_tests - KeyErro...
1 failed, 5 passed in 0.03s
===== ci_C.yml =====
FAILED tests/test_ci.py::test_image_is_published_only_for_version_tags_without_a_written_password
1 failed, 5 passed in 0.05s
===== ci_D.yml =====
FAILED tests/test_ci.py::test_workflow_runs_on_push_and_pull_request - yaml.s...
FAILED tests/test_ci.py::test_workflow_works_in_the_project_folder - yaml.sca...
FAILED tests/test_ci.py::test_workflow_lints_tests_and_builds_the_image - yam...
FAILED tests/test_ci.py::test_image_is_built_only_after_green_tests - yaml.sc...
FAILED tests/test_ci.py::test_image_is_published_only_for_version_tags_without_a_written_password
5 failed, 1 passed in 0.27s
===== ci.yml d'origine =====
6 passed in 0.03s
```

Variante poussée avec une pull request : **A** (PR n°8, [run 47230366645](https://github.com/wennbm06-afk/WennTP7/actions/runs/47230366645)). Journal de l'étape rouge :

```text
##[error]An error occurred trying to start process '/usr/bin/bash' with working directory
'/home/runner/work/WennTP7/WennTP7/TP/tp7'. No such file or directory
```

Étape rouge : `pip install -r requirements.txt` (la première `run`) ; toutes les suivantes et le job `image` sont skipped. La PR a été fermée sans fusion.

**Écart.** Conforme pour A, B, C. Pour D, j'attendais que les 6 tests échouent : 5 seulement, car `test_deploy_compose_pulls_the_published_image` lit `deploy/compose.yaml`, pas `ci.yml`.

**(c)** Les deux erreurs qui laissent la PR d'apparence normale sont **B** et **C** : leur run de PR est vert. La plus dangereuse le jour d'un tag est **B** : sans `needs: test`, l'image est construite et **publiée même si les tests échouent**, donc une version cassée part sur ghcr.io et peut être déployée. C, au contraire, ne publie rien : le déploiement échoue tout de suite (« manifest unknown »), ce qui se voit et ne casse pas la production.

---

## Exercice 2 · Combien de relevés chauds pour l'alarme ?

**(a) Prédiction.** Entraînement : moyenne 59,8 °C, écart-type σ = 10 °C. Après 50 relevés normaux (moyenne ≈ 59,8) et k relevés à +15 °C (moyenne ≈ 74,8), la moyenne du journal monte de 15·k/(50+k) :

```text
e(k) = 15 k / (10 (50 + k)) = 1,5 k / (50 + k)  > 0,5   <=>   k > 25   →   k = 26
```

k = 25 donne exactement 0,500, qui ne déclenche pas (`shift > limit`, strict).

**(b) Mesures** (journal vidé avant chaque essai, `simulate --n 50`, puis `simulate --n k --hotter 15 --seed 2`, puis `drift`) :

```text
k=25 :  temperature_c    écart  0.49   ok        code=0
k=26 :  temperature_c    écart  0.52   DÉRIVE    code=1
```

**(c) Écart formule / mesure** (`python exos/formule.py`, mêmes relevés que `simulate`, sans passer par l'API) :

```text
50 relevés normaux : plus petit k par la formule = 26, par les relevés réels = 26
  k =  25 : formule 0.500   relevés réels 0.493
  k =  26 : formule 0.513   relevés réels 0.517
  moyenne des 50 relevés normaux : 59.64 °C (écart à la référence : -0.16 °C)

500 relevés normaux : plus petit k par la formule = 251, par les relevés réels = 258
  k = 250 : formule 0.500   relevés réels 0.492
  k = 251 : formule 0.501   relevés réels 0.493
  k = 257 : formule 0.509   relevés réels 0.500
  k = 258 : formule 0.511   relevés réels 0.502
```

Vérification par l'API avec 500 normaux : k = 257 → écart 0.50, `ok`, code 0 ; k = 258 → écart 0.50, `DÉRIVE`, code 1 (0,500 et 0,502 s'affichent tous deux 0.50).

L'écart vient de ce que la formule suppose des moyennes exactes : les 50 (ou 500) relevés normaux tirés avec `seed=1` sont en moyenne à 59,64 °C, soit 0,16 °C sous la référence, et les relevés chauds `seed=2` ne sont pas pile à 74,8 °C. Sur 50 relevés, la différence ne change pas le seuil (26 dans les deux cas) ; sur 500, il faut 258 relevés chauds au lieu de 251.

**Conclusion.** Il faut **dix fois plus** de relevés chauds avec 500 relevés normaux (≈ 251–258 au lieu de 26) : l'alarme ne dépend pas du nombre de relevés anormaux, mais de leur **part** dans le journal (plus de la moitié de la taille de l'historique normal). Plus le journal est ancien, plus une panne récente est diluée et détectée tard : c'est l'argument pour l'exercice 3.

---

## Exercice 3 · Une fenêtre récente

**Code.** `python -m maintai.drift --last N` ne garde que les N dernières lignes du journal (`current.tail(N)`, le journal est dans l'ordre d'arrivée). Test ajouté : `test_drift_last_window_sees_recent_hot_readings` (200 normaux + 40 chauds : code 0 sans l'option, 1 avec `--last 40`).

**(a) Prédiction.** Écarts croissants quand la fenêtre se resserre sur les 40 relevés chauds : tout (240) < `--last 100` < `--last 50` < `--last 30`. Calcul attendu : tout ≈ 1,5 × 40/240 = 0,25 ; 100 → 0,6 ; 50 → 1,2 ; 30 → 1,5 (que des chauds).

**(b) Mesures** (`simulate --n 200`, puis `simulate --n 40 --hotter 15 --seed 2`) :

| Fenêtre | Relevés comparés | Écart `temperature_c` | Verdict | Code |
|---|---|---|---|---|
| tout le journal | 240 | 0,21 | ok | 0 |
| `--last 100` | 100 | 0,59 | DÉRIVE | 1 |
| `--last 50` | 50 | 1,19 | DÉRIVE | 1 |
| `--last 40` | 40 | 1,52 | DÉRIVE | 1 |
| `--last 30` | 30 | 1,53 | DÉRIVE | 1 |
| `--last 20` | 20 | — | « il en faut au moins 30 » | 0 |

**Écart.** Classement conforme. « Tout le journal » donne 0,21 au lieu de 0,25 : les 200 relevés normaux sont un peu sous la moyenne d'entraînement, ce qui tire l'écart vers le bas (même effet qu'à l'exercice 2).

**(c) Choix de N** pour une machine qui envoie un relevé par minute : **N = 60**, la dernière heure.
- Pour une **petite fenêtre** : une panne brutale (capteur décroché, surchauffe) se voit en quelques dizaines de minutes au lieu d'être noyée dans des jours d'historique.
- Pour une **grande fenêtre** : la moyenne est plus stable (moins de fausses alertes dues au hasard ou à un pic isolé), et une usure lente, qui monte de quelques dixièmes par jour, n'est visible que sur une longue période.
- Plancher : 30 relevés, en dessous `drift` refuse de conclure. En pratique, on lancerait les deux : `--last 60` pour l'alerte, tout le journal (ou une journée) pour la tendance.

---

## Exercice 4 · Quelle version tourne ?

**Code.** `HealthOut` reçoit un champ `version` (`maintai.__version__`), et `__version__` passe à **0.5.2**.

**(a) Prédiction.** `test_health` échouera : il compare la réponse **entière** à un dictionnaire littéral `{"status": "ok", "model_loaded": True}`, donc un champ de plus le casse. Après le retour arrière en v0.5.0, `/health` répondra `{"status":"ok","model_loaded":true}` **sans** champ `version` : le champ n'existe pas dans le code de la v0.5.0.

**(b) Sorties réelles.**

```text
FAILED tests/test_api.py::test_health
E       AssertionError: assert {'status': 'o...ion': '0.5.1'} == {'status': 'o...loaded': True}
E         Left contains 1 more item:
```

(À ce moment `__version__` valait encore 0.5.1.) Le test vérifie maintenant `status`, `model_loaded` et `version == maintai.__version__`.

Déploiement puis retour arrière, sur le même port 8000 (code de la branche `exos` pour 0.5.2, code du tag `v0.5.0` pour le retour) :

```text
0.5.2        : {"status":"ok","model_loaded":true,"version":"0.5.2"}
retour 0.5.0 : {"status":"ok","model_loaded":true}      (API de nouveau joignable en 3.8 s)
```

La partie Docker (publier `v0.5.2` sur ghcr.io, `MAINTAI_IMAGE=...:v0.5.2` puis `...:v0.5.0` dans `.env`, `docker compose ps` avant et après) se fait sur le PC de déploiement après le tag `v0.5.2`. Ma session de travail ne pouvait télécharger aucune image Docker, donc les deux versions ont été lancées directement avec `uvicorn`, à partir du même modèle.

**Écart.** Conforme, y compris la réponse sans `version` après le retour arrière : c'est justement ce qui permet de savoir quelle version tourne.

**(c)** Il fallait **changer le test**, pas renoncer au champ : ajouter un champ est un changement compatible (les clients lisent `status` et ignorent ce qu'ils ne connaissent pas) ; un test qui interdit tout champ nouveau transforme chaque évolution en régression. Renommer `status` aurait été une **rupture de contrat** : le client Python du TP3 (`MaintaiClient.health()` dans `maintai/client.py`) renvoie la réponse de `/health` telle quelle, donc tout script qui teste `client.health()["status"] == "ok"` tomberait sur une `KeyError` ; de même pour une supervision extérieure (`healthcheck` Docker, sonde d'un outil de surveillance) qui lit ce champ. Dans notre code, ni le client web ni Streamlit ne lisent `/health` (ils n'appellent que `/v1/predict`), et aucun test ne lisait `status` hors de `test_health` : c'est justement pourquoi un tel renommage passerait inaperçu jusqu'en production.

---

## Exercice 5 · Un test de fumée pour l'image

**Code** (job `image` de `ci.yml`, après `docker build`) : `actions/download-artifact@v8` récupère `maintai-modele`, puis une étape lance l'image avec `models/` et `data/` montés, attend `/health` (30 s au plus), exige `"model_loaded":true` et envoie une prédiction avec la clé.

**(a) Prédiction : deux erreurs qui laissent les 50 tests verts mais l'image en panne.**
1. Le `CMD` du `Dockerfile` pointe vers un module qui n'existe pas (`maintai.main:app`) : pytest importe `maintai.api.main` lui-même et ne lit jamais le `CMD`.
2. Une bibliothèque présente dans `requirements.txt` (installée pour les tests) mais oubliée dans `requirements-docker.txt` (installé dans l'image) : `ImportError` au démarrage du conteneur.
Autres cas : un dossier non copié par le `Dockerfile` (`COPY`), un mauvais chemin `MAINTAI_MODELS_DIR` (l'API démarre, mais `model_loaded: false`).

**(b) Sorties réelles.**

Image correcte, branche `exos` ([run 47231100868](https://github.com/wennbm06-afk/WennTP7/actions/runs/47231100868), vert) :

```text
{"status":"ok","model_loaded":true,"version":"0.5.2"}{"failure_probability":0.9553,"alert":true,"threshold":0.3,"model_version":"2026-12-03T23:52:11Z"}
```

Avec `maintai.main:app` dans le `Dockerfile` : en local, `python -m pytest` → **52 passed**. Poussé (PR n°10, [run 47231144676](https://github.com/wennbm06-afk/WennTP7/actions/runs/47231144676)) : job `test` vert, `docker build` vert, test de fumée **rouge** :

```text
ERROR:    Error loading ASGI app. Could not import module "maintai.main".
##[error]Process completed with exit code 1.
```

La PR a été fermée sans fusion.

**Écart.** Conforme : seul le test de fumée voit la panne.

**(c)** pytest ne voit rien parce qu'il teste le **code** dans son propre processus (`from maintai.api.main import app`) ; il n'exécute ni le `Dockerfile` ni la commande de démarrage, et `docker build` ne fait que copier des fichiers et installer des paquets, il ne lance pas l'application. **Coût mesuré :** 4 s quand l'image est bonne (plus le téléchargement de l'artefact, quelques secondes), 32 s quand elle est cassée (attente de `/health`). Cela vaut la peine : c'est la seule vérification qui porte sur ce qu'on livre réellement, et elle s'exécute avant la publication sur un tag, donc une image qui ne démarre pas n'arrive jamais sur ghcr.io.

---

## Exercice 6 · La requête la plus lente

**Code.** `RequestStats` garde `max_ms` ; `/stats` renvoie `max_latency_ms`. Test ajouté : `test_stats_keep_the_slowest_request` (2 ; 3 ; 40 ; 2,5 ms → moyenne 11,9, maximum 40).

**(a) Prédiction.** Non, le maximum ne sera pas proche de la moyenne : il sera 2 à 4 fois plus grand. La requête la plus lente sera la **première** prédiction : premier appel du modèle, imports et caches à froid. Les autres sont identiques et rapides.

**(b) Mesure** (API redémarrée pour remettre les compteurs à zéro, puis `simulate --n 100`) :

```text
100 relevés envoyés à http://localhost:8000 : 9 alertes
{"requests":100,"errors":0,"mean_latency_ms":3.7,"max_latency_ms":11.7,"by_status":{"200":100}}
```

Les durées dans le journal : 1re requête **11,7 ms**, puis 4,7 ; 3,8 ; 3,4 ; 3,5 ms… La deuxième plus lente est la 14e (6,4 ms).

**Écart.** Conforme : le maximum (11,7 ms) vaut un peu plus de 3 fois la moyenne (3,7 ms), et c'est bien la première requête.

**(c)** C'est le **maximum** qui montre « parfois c'est lent » : la moyenne lisse un pic sur 100 requêtes (ici le pic de 11,7 ms ne pèse que 0,08 ms dans la moyenne). On préfère souvent un **centile** (p95 : 95 % des requêtes sont plus rapides) parce que le maximum ne dépend que d'**une** requête exceptionnelle (démarrage à froid, ramasse-miettes) et ne dit pas si la lenteur est fréquente. Pour calculer un p95, il faut garder **toutes les durées** (ou un histogramme par tranches), pas seulement une somme, un compteur et un maximum.

---

## Exercice 7 · Préproduction, puis production

**Montage.** Faute de trois PC, une seule machine : la **production** (code du tag `v0.5.0`) sur le port 8000, la **préproduction** (v0.5.2, branche `exos`) sur le port 8001, chacune avec son propre journal, et la machine elle-même joue le troisième PC qui vérifie par HTTP. Même modèle pour les deux.

**(a) Deux problèmes que la préproduction révèle et que la CI ne voit pas.**
1. L'environnement réel : le `.env` et la clé, les volumes `models/` et `data/` (chemins, artefact dézippé au bon endroit), le pare-feu et le réseau entre les machines.
2. Le comportement avec de vrais relevés et dans la durée : dérive sur les données de la machine, latence sous charge, mémoire ; et la compatibilité avec les clients déjà en service (ici le champ `version` ajouté).

**(b) Quatre critères mesurables, appliqués.**

| # | Commande | Attendu | Obtenu |
|---|---|---|---|
| C1 | `curl http://localhost:8001/health` | `ok`, modèle chargé, version 0.5.2 | `{"status":"ok","model_loaded":true,"version":"0.5.2"}` ✔ |
| C2 | même relevé envoyé à `/v1/predict` sur 8000 et 8001 | même probabilité (même modèle) | 0,9553 et 0,9553 ✔ |
| C3 | `simulate --url http://localhost:8001 --hotter 15`, puis `drift` sur le journal de préprod | DÉRIVE sur `temperature_c`, code 1 | écart 1,54, DÉRIVE, code 1 ✔ |
| C4 | `curl http://localhost:8001/stats` | 0 erreur 5xx, `max_latency_ms` < 100 | 52 requêtes, 0 erreur, max 11,0 ms ✔ |

**Décision : promotion.** La 0.5.2 a été lancée sur le port 8000 à la place de la 0.5.0 :

```text
prod : {"status":"ok","model_loaded":true,"version":"0.5.2"}  coupure 1.5 s
```

**(c)** Oui, la production a été **interrompue** environ 1,5 s (3,8 s pour le retour arrière de l'exercice 4) : l'ancienne instance est arrêtée avant que la nouvelle écoute sur le même port, comme `docker compose up -d` qui recrée le conteneur. Une bascule sans coupure demanderait deux instances derrière un répartiteur (reverse proxy) qui change de cible quand la nouvelle est prête. Si le passage en production devenait automatique après les critères, ce serait du **déploiement continu** (continuous deployment). Aujourd'hui c'est de la **livraison continue** (continuous delivery) : la CI produit une image prête à déployer, et un humain décide en changeant une ligne du `.env`.

---

## Exercice 8 · Enquête sur un incident

**(a) Prédiction : trois explications possibles d'une hausse des alertes, et le chiffre qui confirmerait chacune.**

| Explication | Chiffre qui la confirmerait |
|---|---|
| La machine s'use réellement (roulement, échauffement) | plusieurs capteurs bougent ensemble : vibration **et** température en hausse, progressivement |
| Un capteur est défaillant ou mal fixé | **une seule** variable change, brusquement, sans effet sur les autres (corrélation ≈ 0) |
| L'usage a changé la nuit (charge plus forte, autre production) | `load_pct` plus élevé la nuit, les autres variables suivent la charge |

**(b) Mesures.** `drift` (incident.jsonl copié comme journal) :

```text
tout (300)   : temperature_c 0.04 ok  | vibration_mm_s 0.66 DÉRIVE | load_pct 0.00 ok | runtime_hours 0.00 ok
--last 100   : temperature_c 0.05 ok  | vibration_mm_s 1.60 DÉRIVE | load_pct 0.07 ok | runtime_hours 0.10 ok
--last 60    : temperature_c 0.11 ok  | vibration_mm_s 1.75 DÉRIVE | load_pct 0.02 ok | runtime_hours 0.11 ok
```

Moyennes heure par heure (`python exos/analyse_incident.py`, `resample("1h", on="time")`, heures UTC) :

```text
                           temperature_c  vibration_mm_s  load_pct  part_alertes
2026-11-24 06:00:00+00:00          61.79            2.69     55.75          0.17
  ...  (de 06 h à 19 h : vibration entre 2,0 et 3,8, alertes 8 à 17 %)
2026-11-24 18:00:00+00:00          59.85            3.78     50.90          0.17
2026-11-24 19:00:00+00:00          63.79            3.73     55.55          0.17
2026-11-24 20:00:00+00:00          60.29            4.08     67.51          0.33
2026-11-24 21:00:00+00:00          56.42            6.59     66.00          0.50
2026-11-24 22:00:00+00:00          59.81            6.36     60.29          0.58
2026-11-24 23:00:00+00:00          61.08            6.25     64.40          0.50
2026-11-25 00:00:00+00:00          57.52            5.56     68.89          0.33
2026-11-25 01:00:00+00:00          59.50            5.82     58.45          0.50
2026-11-25 02:00:00+00:00          61.75            6.57     67.99          0.58
2026-11-25 03:00:00+00:00          64.64            6.09     57.20          0.50
2026-11-25 04:00:00+00:00          58.48            7.05     55.38          0.67
2026-11-25 05:00:00+00:00          62.28            6.27     54.03          0.42
2026-11-25 06:00:00+00:00          57.12            7.62     65.52          0.67
```

Jour (6 h – 21 h) contre nuit (21 h – 6 h) :

| Variable | Jour | Nuit | Rapport nuit / jour |
|---|---|---|---|
| `temperature_c` | 60,25 | 60,16 | 1,00 |
| `vibration_mm_s` | 3,33 | 6,28 | **1,89** |
| `load_pct` | 59,83 | 61,40 | 1,03 |
| `failure_probability` | 0,163 | 0,429 | 2,63 |
| part d'alertes | **19 %** | **51 %** | 2,72 |

Corrélation de la vibration avec les autres capteurs : température −0,02, charge 0,04, `runtime_hours` 0,03 (avec la probabilité de panne : 0,78). `runtime_hours` : 152 baisses sur 299 intervalles, saut médian de 5 837 h en 5 minutes.

**Écart avec la prédiction.** Une seule des trois explications tient : seule la vibration bouge (×1,9), la température et la charge sont stables la nuit. Pas de changement d'usage (charge +3 % seulement), et pas de signature d'usure thermique.

**(c) Usure ou capteur ?**
- **Forme du changement :** la vibration passe d'environ 3 à environ 6,3 mm/s **en une heure** (entre 20 h et 21 h), puis reste sur un plateau. Une usure de roulement progresse plutôt sur des jours ou des semaines ; une marche aussi nette fait penser à un capteur desserré, déplacé ou recalibré.
- **Autres capteurs :** la température ne bouge pas (60,2 °C jour et nuit, corrélation −0,02 avec la vibration). Un roulement qui vibre deux fois plus frotte et chauffe ; ici, aucune trace thermique.
- Le plateau monte légèrement en fin de nuit (7,05 à 4 h, 7,62 à 6 h) : à surveiller, car cela peut aussi être le début d'une vraie dégradation. Par ailleurs, `runtime_hours` saute de milliers d'heures dans les deux sens toutes les 5 minutes : ce compteur n'est pas fiable dans ce journal, ce qui invite à se méfier de la chaîne de mesure.

**Note pour la maintenance (cinq lignes).**

> Depuis hier 20 h–21 h, la vibration mesurée sur la machine a doublé (≈ 3 → 6,3 mm/s) d'un coup, puis s'est stabilisée.
> Température et charge sont restées normales, sans aucun lien avec la vibration : la piste du capteur de vibration est la plus probable.
> Ce saut explique à lui seul la hausse des alertes la nuit (19 % le jour, 51 % la nuit).
> À faire : vérifier la fixation, le câble et l'étalonnage du capteur de vibration, et contrôler le compteur d'heures, incohérent.
> Si le capteur est bon, inspecter le roulement au prochain arrêt ; en attendant, suivre `drift --last 60` sur la vibration.

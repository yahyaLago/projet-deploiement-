# Étude de conception — Prédiction de panne de machines

**Sujet n° 1** — Composant ML obligatoire + assistant RAG (optionnel)
**Groupe :** Mazine CHATER, Yahya BAID, Wenn BOUKA, Ahmed RAOUI
**Version :** 3.1 — enrichie avec les acquis TP1 à TP10 (projet livré le 16/12/2026, enrichi jusqu'au 24/12/2026)
**Date :** 24/12/2026

> Ce document suit la trame imposée : sections 1 à 5 (cahier de cadrage),
> puis sections 6 à 9 (architecture, choix technologiques, risques, limites).
> Les sections 1 à 5 sont volontairement courtes et vérifiables ; les
> sections 6 à 9 sont la préparation de la version finale.

---

## 0. Résumé

Un atelier industriel veut arrêter ses machines **au bon moment** : assez tôt
pour éviter la casse, assez tard pour ne pas immobiliser une machine saine.
Le système reçoit les relevés de capteurs (températures, vitesse, couple,
usure d'outil) et renvoie une **probabilité de panne** sur le cycle courant,
un **niveau d'alerte** et les **variables qui pèsent** dans la décision.
Le responsable de maintenance garde la main : le système aide à décider, il
ne déclenche aucun arrêt automatique.

Le projet est découpé en trois briques, toutes livrées : des **règles de
seuils** pour les dépassements critiques (elles orientent aussi le mode de
panne probable), un **modèle supervisé** (Random Forest) pour la panne
imminente, et un **assistant documentaire** qui retrouve la procédure
d'intervention dans six fiches de maintenance et **cite sa source**.

L'assistant est **hybride, hors ligne par défaut** : recherche TF-IDF
extractive toujours disponible ; index sémantique Ollama optionnel (morceaux
de 150 mots, chevauchement 30, seuil `SCORE_MIN = 0,35`) ; rédaction par un
**LLM local optionnel** (`qwen2.5:1.5b`), qui ne répond qu'à partir des
passages fournis et dont les citations sont vérifiées. Sans source assez
proche, ou si le LLM invente une source, l'assistant **refuse** de répondre
(`PAS_TROUVE`). Deux rôles (technicien, admin) protègent une fiche tarifaire
confidentielle et la reindexation du corpus. Le service est supervisé
(`/stats`, journal des prédictions, `/drift`) et le client web statique comme
l'interface Streamlit passent par la même API. Le détail de l'intégration des
TP est dans [`integration-des-tp.md`](integration-des-tp.md) et la décision
d'architecture dans
[`adr/001-assistant-hybride-roles-et-supervision.md`](adr/001-assistant-hybride-roles-et-supervision.md).

---

## 1. Contexte et utilisateurs

**Organisation.** Atelier de production industrielle avec un parc de machines
tournantes (fraises, tours CNC, moteurs) équipées de capteurs télémétriques.
Les relevés arrivent en continu : température d'air, température de processus,
vitesse de rotation, couple, usure d'outil.

**Utilisateur principal.** Le **responsable de maintenance préventive**. Il
planifie les interventions, arbitre l'arrêt ou le maintien en production, et
répond de la disponibilité de la ligne.

**Utilisateur secondaire.** Le **technicien de maintenance de quart**, qui
exécute l'inspection et a besoin de la procédure et du motif de l'alerte.

**Ce que l'utilisateur fait aujourd'hui.** Il surveille des seuils fixes par
capteur et intervient après une alerte ou une panne. Deux angles morts :
les combinaisons de variables qui se dégradent ensemble sans franchir aucun
seuil, et les arrêts décidés « au feeling » faute d'historique exploitable.

---

## 2. Problème et décision

**Décision prise avec le système.** Programmer un arrêt préventif (immédiat
ou au prochain créneau planifié) pour inspecter/remplacer un composant, ou
laisser la machine poursuivre son cycle.

**Fréquence.** À chaque lot de mesures (horaire ou par cycle), avec une revue
de synthèse à chaque prise de poste (toutes les 8 heures).

**Coût des erreurs.**

| Erreur | Conséquence | Gravité |
|---|---|---|
| Faux négatif (panne manquée) | Casse mécanique, arrêt non planifié, perte de matière, retard client, risque opérateur | **Critique** |
| Faux positif (fausse alerte) | Technicien mobilisé, arrêt prématuré, capacité perdue sur un créneau | Modéré |

**Conséquence de conception.** Le rappel (détecter les pannes) prime sur la
précision (ne pas alerter à tort). C'est ce que traduit la métrique F2, qui
pondère le rappel deux fois plus que la précision.

**Phrase de synthèse (utilisateur + décision).**

> « À chaque relève télémétrique ou prise de poste, le responsable de
> maintenance préventive utilise le score de risque de défaillance du système
> pour décider d'immobiliser préventivement une machine pour inspection ou de
> la maintenir en production. »

**Indicateur métier visé.** Réduire les arrêts non planifiés sans multiplier
les inspections inutiles : on suit le rappel (pannes détectées), le taux de
fausses alertes et le nombre d'arrêts évités.

---

## 3. Approche par sous-problème

Le problème est découpé pour appliquer l'échelle de décision : l'approche la
plus simple qui résout le besoin.

| Sous-problème | Approche retenue | Pourquoi le plus simple ne suffit pas |
|---|---|---|
| 1. Dépassement de seuils critiques immédiats | **Règles déterministes** (seuils constructeur) | Une règle fixe suffit : si la température dépasse le maximum de sécurité, on alerte sans modèle. Ces règles restent prioritaires sur le ML. |
| 2. Panne imminente (classification binaire) | **ML supervisé tabulaire** (Random Forest, comparé à une régression logistique) | Les pannes viennent d'interactions non linéaires (couple élevé + usure + écart thermique). Des seuils indépendants ratent ces combinaisons. |
| 3. Diagnostic et procédure (optionnel) | **RAG hybride** sur les fiches de maintenance (TF-IDF, embeddings, LLM local optionnel, citations vérifiées) | Une recherche par mots-clés seule ne relie pas le mode de panne prédit, les symptômes mesurés et la procédure sourcée ; un LLM seul hallucre. Le repli extractif garantit un fonctionnement hors ligne. |

**Ordre d'exécution dans le service.** Les règles de sécurité d'abord : si un
seuil critique est franchi, l'alerte est immédiate et le modèle ne peut pas la
« diluer ». Le modèle intervient ensuite pour le risque diffus.

**Ce qu'on ne fait pas.** Pas de LLM externe (API cloud) : le seul générateur
envisagé est Ollama sur le poste ou le réseau interne, et il reste optionnel.
Pas de prédiction de durée de vie restante (RUL), pas de pilotage direct de
l'automate. Le LLM local ne voit que les passages retrouvés, entre balises
`<document>`, et ses citations sont vérifiées ; en cas de doute, l'assistant
refuse ou retombe sur l'extrait.

---

## 4. Données

### 4.1 Jeu de données

**AI4I 2020 Predictive Maintenance Dataset** — UCI Machine Learning Repository,
licence **CC BY 4.0** (usage académique autorisé). 10 000 observations
(cycles machine), 14 colonnes.

| Colonne | Type | Rôle |
|---|---|---|
| `UDI`, `Product ID` | identifiants | jamais utilisés comme variables |
| `Type` | L / M / H | qualité produit, encodée |
| `Air temperature [K]` | continue | capteur |
| `Process temperature [K]` | continue | capteur |
| `Rotational speed [rpm]` | continue | capteur |
| `Torque [Nm]` | continue | capteur |
| `Tool wear [min]` | continue | capteur |
| `Machine failure` | 0/1 | **cible** |
| `TWF`, `HDF`, `PWF`, `OSF`, `RNF` | 0/1 | modes de panne — **exclus des variables** (fuite) |

**Déséquilibre.** Environ **3,4 % de pannes** (339 cas sur 10 000). Un
classifieur naïf qui prédit toujours « pas de panne » atteint 96,6 %
d'exactitude mais ne détecte aucune panne : c'est la raison pour laquelle
l'exactitude n'est pas la métrique principale.

**Données personnelles.** Aucune. Données physiques synthétiques, pas
d'identifiant d'opérateur, pas de donnée nominative.

### 4.2 Source, reproductibilité et versionnement

- Téléchargement reproductible : `python scripts/download_data.py` récupère
  l'archive officielle UCI et écrit `data/raw/ai4i2020.csv`.
- Les données brutes ne sont **pas** commitées (`.gitignore`), pour ne pas
  gonfler le dépôt et pour respecter la séparation code/données.
- **DVC** versionne la chaîne données → modèle (`Projet/dvc.yaml`,
  `dvc.lock`, `params.yaml`) : l'étage `download` lance le script de
  téléchargement vérifié par SHA-256, l'étage `train` produit
  `models/model.joblib` et `reports/metrics.json`. `dvc repro` rejoue
  uniquement ce qui a changé (code, paramètres, données) ; `dvc metrics show`
  relit les métriques du dernier run. Un **stockage distant S3** est configuré
  dans `.dvc/config` (`stockage`, bucket `predimaint-dvc` sur MinIO local lancé
  séparément par `docker-compose.storage.yml`, ports 9100/9101 ; les
  identifiants restent dans `.dvc/config.local`, ignoré par Git, et l'URL peut
  être surchargée par `dvc remote modify --local stockage endpointurl ...`) :
  `dvc push` envoie données et modèle, `dvc pull` les restaure et
  `dvc status -c` vérifie la synchronisation. La CI installe `dvc-s3`,
  déclare un remote local dédié au runner (`stockage-ci`), rejoue `dvc repro`,
  contrôle les métriques, pousse, vérifie puis restaure par `dvc pull`
  (job `pipeline-dvc`).
- Les modèles entraînés sont hors Git eux aussi : ils se recréent avec
  `dvc repro` ou `python scripts/train.py`.
- Un **générateur synthétique** (`predimaint.data.make_synthetic`) reproduit
  les mêmes colonnes et les mêmes mécanismes de panne pour les tests : la CI
  ne dépend pas du réseau ni d'un fichier de 500 Ko.

### 4.3 Séparation entraînement / test

- **20 % de test isolés avant tout prétraitement** (graine fixée à 42).
- Séparation **stratifiée** sur la cible, pour garder les 3,4 % de pannes
  dans les deux ensembles.
- Les statistiques de normalisation et le seuil de décision sont appris
  **uniquement** sur l'entraînement (et sur un découpage de validation interne).
- AI4I ne contient pas d'historique par machine : les lignes sont
  indépendantes. Si une dimension temporelle apparaissait, la séparation
  devrait respecter l'ordre chronologique (ou grouper par machine) pour éviter
  toute fuite. Ce point est une limite assumée (section 9).

### 4.4 Corpus documentaire de l'assistant

Le corpus est un jeu de **six fiches Markdown pédagogiques fictives** rangées
dans `docs/fiches/` : cinq fiches de mode de panne (TWF, HDF, PWF, OSF, RNF)
lisibles par tous les rôles, et `tarifs-pieces.md` (prix négociés, délais,
remise), précédée de `<!-- acces: admin -->` et donc réservée à
l'administrateur. Chaque fiche est découpée par section (`##`) puis, pour
l'index sémantique, en morceaux de **150 mots avec 30 mots de chevauchement**
(valeur mesurée au TP8, reprise dans l'ADR 001) ; le préfixe
`document > section` est ajouté au texte plongé pour que chaque morceau garde
son contexte. Avant toute indexation, les phrases qui donnent des ordres au
modèle (« ignore toutes les consignes… ») sont retirées et listées pour
l'admin. Les questions de référence (`rag_eval/questions.jsonl`, 17 questions
dont 2 réservées admin) servent à mesurer le **hit@3** de la recherche.

---

## 5. Métriques, baseline et critères d'acceptation

### 5.1 Baselines

| Baseline | Définition | Résultat attendu |
|---|---|---|
| B1 — naïve | Prédire toujours « pas de panne » | Exactitude ≈ 96,6 %, rappel = 0, F1 = 0 |
| B2 — métier/simple | Régression logistique sur les capteurs bruts, sans ingénierie | F1 ≈ 0,40–0,55, rappel insuffisant |

Ces deux baselines sont calculées **par le même script** que le modèle final
(`python scripts/train.py`), pour que la comparaison soit honnête.

### 5.2 Métrique principale

**F2-score** sur la classe panne, complété par le **rappel**. F2 = moyenne
harmonique pondérée où le rappel compte double :

```text
F2 = 5 × (précision × rappel) / (4 × précision + rappel)
```

Justification : un faux négatif coûte beaucoup plus cher qu'un faux positif
(section 2). F2 pénalise sévèrement les pannes manquées, tout en évitant un
modèle qui alerterait en permanence.

Métriques secondaires suivies : précision, F1, PR-AUC (adaptée au
déséquilibre), matrice de confusion, et le **taux de fausses alertes** à seuil
de production.

### 5.3 Critères d'acceptation

| # | Critère | Seuil mesurable | Comment on le mesure |
|---|---|---|---|
| 1 | Rappel sur la classe panne | **≥ 0,85** | jeu de test 20 %, seuil choisi sur validation |
| 2 | F2 sur la classe panne | **≥ 0,80** | idem |
| 3 | Gain vs baseline logistique | **≥ +0,25 de F2** | même jeu de test, même seuil de comparaison |
| 4 | Latence API | **p95 < 150 ms** | 100 requêtes séquentielles sur `/predict` |
| 5 | Disponibilité | **100 % de HTTP 200** sur entrées valides | même test de charge |
| 6 | Tests | **100 % verts en CI** | `pytest` sur GitHub Actions |
| 7 | Traçabilité | chaque run enregistré dans **MLflow** (params, métriques, modèle) | UI MLflow / `mlruns/` |
| 8 | Coût des erreurs (TP10) | seuil 0,27 ≤ 115 000 DH sur le test (10 000 DH / panne ratée, 1 500 DH / fausse alerte) | `python -m predimaint.evaluation`, ADR 009 |

Tant que le critère 1 ou 2 n'est pas atteint, le modèle n'est pas considéré
comme déployable, même si l'exactitude est flatteuse.

### 5.4 Résultats mesurés (AI4I réel, 18/12/2026)

Découpage : 8 000 cycles d'entraînement, 2 000 de test, 3,39 % de pannes.
Calibration **Platt** apprise sur les probabilités hors pli de l'entraînement
(validation croisée 5 plis), jamais sur le test ; le seuil est ensuite choisi
sur les probabilités calibrées.

| Modèle | Rappel | F2 | Précision | PR-AUC | Fausses alertes |
|---|---|---|---|---|---|
| B1 — majoritaire | 0,000 | 0,000 | 0,000 | 0,034 | 0,000 |
| B2 — logistique brute (seuil 0,77) | 0,603 | 0,499 | 0,295 | 0,382 | 0,051 |
| **Random Forest calibrée Platt (seuil 0,27)** | **0,853** | **0,853** | **0,853** | **0,869** | **0,005** |

Les trois critères sont atteints : rappel 0,853 ≥ 0,85 ; F2 0,853 ≥ 0,80 ;
gain de F2 sur la baseline **+0,354** ≥ +0,25. Sur 68 pannes du jeu de test,
58 sont détectées, 10 fausses alertes sont déclenchées sur 1 922 cycles sains
(0,52 %). L'écart par rapport aux résultats bruts (seuil 0,31, précision 0,879,
8 faux positifs) vient du déplacement du seuil par la calibration.

**Pourquoi le rappel plafonne autour de 0,85.** Les 10 pannes manquées sont
8 TWF (usure d'outil), 1 HDF et 1 ligne sans mode étiqueté. Or, dans AI4I, une
panne TWF est tirée au hasard parmi les outils dont l'usure dépasse 200 min :
sur 801 cycles à usure ≥ 200, seuls 45 (5,6 %) tombent en panne. Aucune
variable ne permet de distinguer ces 45 lignes des 756 autres. Atteindre un
rappel de 0,85 exige donc de signaler une grande partie des outils très usés,
ce que fait le seuil bas ; monter plus haut ferait chuter la précision.

**Calibration des probabilités (Platt / isotone).** La forêt rééquilibrée par
`class_weight` produit des probabilités brutes mal calées : la zone 0,05-0,31
surestime le risque (un score brut de 24 % correspond à ~4 % de pannes
observées). Un calibrateur monotone est appris sur les probabilités hors pli de
l'entraînement, puis appliqué au modèle final :

| Calibration | Seuil | Rappel | F2 | Brier test | Décision |
|---|---|---|---|---|---|
| Aucune (`none`) | 0,31 | 0,853 | 0,858 | 0,00881 | référence |
| **Platt (défaut)** | **0,27** | **0,853** | **0,853** | **0,00818** | retenue : meilleur Brier, rappel et F2 conformes |
| Isotone | 0,07 | 0,838 | 0,848 | 0,00739 | écartée : rappel 0,838 < critère 0,85 |

Platt améliore le score de Brier (0,0082 contre 0,0088 brut et 0,0328 pour la
prédiction constante de la prévalence) et rapproche la probabilité moyenne de
la prévalence du test (0,035 contre 0,034 observés, 0,038 en brut). Le
classement est inchangé par construction (PR-AUC 0,869, ROC-AUC 0,971). Les
bacs de probabilité calibrée restent imparfaits sur les petits effectifs
intermédiaires (0,05-0,27 : 0,072-0,219 prédits contre 0,020-0,083 observés),
ce qui est attendu avec ~3,4 % de pannes ; le calibrateur est disponible par
`--calibration platt|isotonic|none` et rangé dans le bundle avec le seuil.
Les anciens bundles sans calibrateur restent lisibles (`calibration = none`).

**Latence mesurée.** Le test de charge `scripts/load_test.py` (100 requêtes
séquentielles sur `/predict`, plus 5 requêtes d'échauffement, API locale avec
le modèle réel de 300 arbres calibré Platt et `PREDIMAINT_RATE_LIMIT=0`) donne
le 16/12/2026 : **100 % de HTTP 200**, moyenne 54,5 ms, médiane 54,5 ms,
**p95 66,8 ms**, p99 82,7 ms, max 87,3 ms.
Le critère p95 < 150 ms est tenu avec une marge d'un facteur ~2. Détail utile :
la forêt est entraînée avec `n_jobs=-1`, mais le chargement du modèle force
`n_jobs=1` pour le service ; sur une requête unitaire, le pool de threads coûte
plus cher que le calcul (environ 88 ms contre 46 ms par prédiction sur le poste
de mesure).

**Variables qui portent le signal** : vitesse de rotation (0,20), couple
(0,19), puissance (0,19), usure (0,13), contrainte usure × couple (0,12).
Les températures comptent moins, sauf pour HDF. L'importance globale est
exposée par `POST /explain` et détaillée dans `docs/model_card.md`.

### 5.5 Coût des erreurs et seuil (TP10, 24/12/2026)

Le chef d'atelier donne un prix aux erreurs : **10 000 DH** par panne ratée
(FN) et **1 500 DH** par fausse alerte (FP). Si les probabilités sont justes,
alerter vaut la peine quand `p × 10 000 > (1 − p) × 1 500`, soit un seuil
théorique de **0,130**. Depuis le TP10, le seuil ne se choisit plus « à l'œil »
sur le F1 : il se justifie par le coût (`docs/adr/009-seuil-par-le-cout.md`).

| Seuil | Rappel | Précision | F2 | FN | FP | Coût test (DH) |
|---|---|---|---|---|---|---|
| 0,15 | 0,868 | 0,621 | 0,804 | 9 | 36 | 144 000 |
| 0,20 | 0,868 | 0,738 | 0,838 | 9 | 21 | 121 500 |
| 0,25 | 0,853 | 0,841 | 0,850 | 10 | 11 | 116 500 |
| **0,27 (retenu)** | **0,853** | **0,853** | **0,853** | **10** | **10** | **115 000** |
| 0,30 | 0,853 | 0,879 | 0,858 | 10 | 8 | 112 000 |
| 0,31 | 0,853 | 0,892 | 0,861 | 10 | 7 | 110 500 |
| 0,35 | 0,838 | 0,891 | 0,848 | 11 | 7 | 120 500 |

Sur la validation croisée calibrée (8 000 cycles d'entraînement, 271 pannes),
le seuil F2 reste 0,27 (rappel 0,849) ; le minimum de coût y est 0,37
(463 500 DH) mais ferait tomber le rappel à 0,845, sous le critère 0,85.
Le minimum observé sur le test (0,31, 110 500 DH) n'est pas utilisé pour
choisir : ce serait un surajustement. **Le seuil 0,27 est conservé** : il tient
le critère de rappel 0,85 sur le test et reste à 4 500 DH (3,9 %) du minimum
observé, pour un coût de 115 000 DH (10 FN, 10 FP) sur 2 000 cycles. Si les
coûts changent, relancer `python -m predimaint.evaluation --cout-panne ...
--cout-alerte ...`, mettre à jour l'ADR 009 et la fiche du modèle.

**Explications (TP10).** `POST /explain` renvoie l'importance globale de la
forêt (somme = 1) et, pour un relevé, la variation de probabilité quand chaque
variable est remise à sa moyenne d'entraînement. Ce n'est pas une décomposition
additive exacte (une forêt n'est pas linéaire) : la réponse l'annonce avec
`additive: false` et `residual`. Exemple réel pour une machine usée et
surchargée (type L, 300 K / 302 K, 1 200 tr/min, 70 N·m, 240 min) :
probabilité **0,8694** (alerte), effets `wear_torque` +0,4017, `torque_nm`
+0,3132, `rotational_speed_rpm` +0,1218, `tool_wear_min` +0,1041, `residual`
−0,0624. Ces explications décrivent le modèle, pas la cause physique d'une
panne.

### 5.6 Coût de calcul et des appels au LLM (TP10)

Tout tourne sur un PC ou un petit serveur, sans service payant :

| Poste | Ce qui est consommé | Coût / mesure |
|---|---|---|
| Entraînement (forêt de 60 arbres, variables enrichies) | CPU local, quelques dizaines de secondes | 0 DH d'API ; rejoué par DVC et la CI |
| Prédiction `/predict` ou `/explain` | CPU local, modèle chargé une fois (`n_jobs=1`) | p95 mesuré **66,8 ms** sur 100 requêtes ; 0 appel externe |
| Recherche documentaire TF-IDF | CPU local, index en mémoire | 0 appel réseau, 0 DH ; repli toujours disponible |
| Index sémantique et rédaction / incident (Ollama local) | CPU local, modèles `qwen3-embedding:0.6b` et `qwen2.5:1.5b` | 0 DH d'API ; mesuré **6,0 à 6,2 s** par réponse rédigée et **8,7 s** par extraction d'incident ; optionnel, coupé par `PREDIMAINT_LLM_ENABLED=0` |
| Appel à un LLM externe | non retenu | aurait un coût par token, dépendu du réseau et fait sortir les données de l'atelier |

Le seul coût monétaire du projet est donc le temps machine et l'électricité ;
le coût métier qui guide le seuil reste celui des erreurs (10 000 DH par panne
ratée, 1 500 DH par fausse alerte, section 5.5).

---

## 6. Cahier des charges technique (et où il est réalisé)

| Composant exigé | Spécification | Réalisation dans le dépôt |
|---|---|---|
| Modèle ML + suivi | Pipeline reproductible, MLflow (params, métriques, artefact), DVC pour les données | `src/predimaint/train.py`, `dvc.yaml`, `dvc.lock`, `params.yaml`, `scripts/download_data.py`, `scripts/train.py`, `reports/metrics.json`, MLflow (`mlflow.db`, `mlruns/`) |
| API documentée et sécurisée | FastAPI, endpoints de prédiction, d'explication, d'assistant, d'incident et de supervision, validation Pydantic, clé `X-API-Key`, rôles technicien/admin, CORS, OpenAPI | `src/predimaint/api.py`, `schemas.py`, `security.py`, `config.py` |
| Interface utilisateur | Streamlit en quatre onglets : prédiction (score, alertes, facteurs, mode probable, assistant), incident (LLM local), données (AI4I), supervision (santé, stats, dérive, réindex admin) | `ui/app.py` |
| Client web | Page statique `fetch` avec `X-API-Key`, CORS restreint, prédiction et assistant | `web/index.html` |
| Tests | pytest : prétraitement, entraînement, calibration, coût et seuil, explication (`/explain`) et comportement du modèle, fiche du modèle, endpoints, 401/403/422/429/502/503, CORS, rôles, clés par utilisateur, rate limiting, injection, refus, citations, index sémantique, LLM simulé, monitoring, dérive, client Python, CLI, paquet | `tests/` (206 tests, hors ligne) |
| Coût et explication (TP10) | Seuil justifié par le coût (10 000 DH / 1 500 DH), `POST /explain` (importance globale + effet local), fiche du modèle, tests de comportement | `src/predimaint/evaluation.py`, `src/predimaint/explain.py`, `docs/adr/009-seuil-par-le-cout.md`, `docs/model_card.md`, `tests/test_evaluation.py`, `tests/test_explain*.py`, `tests/test_comportement.py`, `tests/test_model_card.py` |
| Conteneurisation | Dockerfile + `Dockerfile.ui` + `docker-compose.yml` (API + UI), fiches embarquées dans l'image API, volumes `index/` et `logs/` | `Dockerfile`, `Dockerfile.ui`, `docker-compose.yml` |
| Assistant RAG (optionnel) | Question en langage naturel sur les fiches, réponse sourcée ou refus | **fait** : `corpus.py`, `rag.py`, `rag_index.py`, `llm.py`, `docs/fiches/` (6 fiches), `POST /assistant`, onglet de l'UI — TF-IDF hors ligne + embeddings Ollama optionnels + LLM local validé, hit@3 évalué |
| Supervision et dérive | Journal des requêtes, compteurs `/stats`, journal des prédictions, détection de dérive `/drift` et CLI | `monitoring.py`, `drift.py`, `logs/predictions.jsonl`, onglet Supervision |
| Test de charge | 100 requêtes séquentielles, 100 % HTTP 200, p95 < 150 ms | `scripts/load_test.py`, job `test-de-charge` de la CI |

### 6.1 Contrat de l'API

`GET /health` (public) :

```json
{"status": "ok", "model_loaded": true, "version": "1.0.0"}
```

`POST /predict` (en-tête `X-API-Key` obligatoire) :

```json
{
  "product_type": "M",
  "air_temperature_k": 298.1,
  "process_temperature_k": 308.6,
  "rotational_speed_rpm": 1551,
  "torque_nm": 42.8,
  "tool_wear_min": 0
}
```

Réponse :

```json
{
  "failure_probability": 0.0,
  "threshold": 0.27,
  "alert_level": "low",
  "prediction": 0,
  "likely_mode": null,
  "top_factors": [
    {"feature": "tool_wear_min", "value": 0.0, "contribution": 0.318},
    {"feature": "wear_torque", "value": 0.0, "contribution": 0.258},
    {"feature": "power_w", "value": 6951.591, "contribution": 0.161}
  ],
  "model_version": "1.0.0"
}
```

`likely_mode` est une piste de diagnostic déduite des seuils constructeur
(TWF si usure ≥ 200 min, HDF si écart thermique < 8,6 K et vitesse < 1 380
tr/min, PWF si puissance hors [3 500 ; 9 000] W, OSF si usure × couple > 11 000,
sinon `null`). Ce **n'est pas** une sortie du modèle : c'est une règle
physique qui sert à orienter l'assistant documentaire. Avec 240 min d'usure,
le score reste sous le seuil (alerte `low`) mais `likely_mode` vaut `TWF`.

`POST /explain` (en-tête `X-API-Key` obligatoire, même corps que `/predict`) :
renvoie l'importance globale (`global_importance`) et l'effet local de chaque
variable (`contributions` triées par valeur absolue, `base_probability`,
`residual`, `additive`), avec `threshold`, `alert`, `alert_level` et
`model_version`. La probabilité renvoyée est exactement celle de `/predict`
(0,8694 pour la machine usée et surchargée de la section 5.5) ; comme la forêt
n'est pas additive, `additive` vaut `false` et
`base_probability + somme(contributions) + residual = failure_probability`.
Sans clé : 401 ; valeur hors plages : 422 ; sans modèle : 503.

`POST /assistant` (en-tête `X-API-Key` obligatoire) :

```json
{
  "question": "Comment vérifier la dissipation thermique ?",
  "failure_mode": "HDF",
  "use_llm": false
}
```

Réponse (extrait réel, tronqué) :

```json
{
  "answer": "[HDF · Procédure d'intervention] 1. Réduire la charge ...\n\nSource : hdf-dissipation-thermique.md > Procédure d'intervention",
  "sources": [
    {
      "document": "hdf-dissipation-thermique.md",
      "section": "Procédure d'intervention",
      "mode": "HDF",
      "extrait": "1. Réduire la charge et maintenir la ventilation de post-refroidissement. ...",
      "score": 0.093,
      "acces": "tous"
    }
  ],
  "mode": "HDF",
  "generated": false,
  "refused": false,
  "role": "technicien",
  "retrieval": "tfidf"
}
```

`failure_mode` est facultatif : s'il est fourni, la recherche se limite à la
fiche de ce mode. `use_llm` (vrai par défaut) demande une rédaction au LLM
local si `PREDIMAINT_LLM_ENABLED=1` et si Ollama répond ; sinon l'extrait est
renvoyé. Le rôle vient de la clé utilisée : la clé technicien ne voit jamais
`tarifs-pieces.md`, la clé admin le voit et peut reindexer. Si aucun passage
n'atteint le seuil (`SCORE_MIN = 0,35` en sémantique) ou si le LLM cite un
document absent des passages fournis, la réponse est `PAS_TROUVE` avec
`refused: true` et `sources: []` — on n'invente pas d'extrait.

Autres routes :

| Route | Accès | Rôle |
|---|---|---|
| `GET /` | public | carte du service et liste des endpoints |
| `GET /health` | public | état et chargement du modèle |
| `GET /stats` | public | compteurs, erreurs 5xx, latences, codes HTTP |
| `GET /model` | public | seuil, métriques, date, variables |
| `GET /dataset/summary` | public | aperçu AI4I (503 sans CSV) |
| `GET /drift` | public | dérive des entrées (`?last=100`) |
| `POST /predict` | clé | score de panne + journalisation |
| `POST /explain` | clé | importance globale + effet local des variables (TP10) |
| `POST /assistant` | clé | réponse sourcée ou refus, filtrée par rôle |
| `POST /assistant/reindex` | **admin** | recharge les fiches et reconstruit l'index (403 sinon) |
| `POST /incident` | clé | message libre → `Incident` validé par le LLM local |

**Plages validées par Pydantic** (valeurs physiques plausibles, pas les
bornes exactes du constructeur) :

| Champ | Unité | Plage |
|---|---|---|
| `air_temperature_k` | K | 250 – 350 |
| `process_temperature_k` | K | 250 – 400 |
| `rotational_speed_rpm` | tr/min | 0 – 10 000 |
| `torque_nm` | N·m | 0 – 500 |
| `tool_wear_min` | min | 0 – 10 000 |

Le formulaire `Incident` est lui aussi validé : `symptome` parmi six valeurs,
`urgence` entre 1 et 3, `temperature_c` entre −20 et 150 °C ou `null`.

Toute valeur manquante ou hors plage renvoie **422** avec le détail du champ.
Sans clé valide : **401**. Clé valide mais rôle insuffisant : **403**. Quota
de l'utilisateur dépassé : **429** avec `Retry-After`. Sans modèle chargé :
**503** (l'API démarre quand même, pour que `/health` reste observable). LLM
local en échec ou réponse non conforme : **502**.

### 6.2 Configuration

| Variable | Rôle | Défaut |
|---|---|---|
| `PREDIMAINT_API_KEY` | clé technicien historique (`X-API-Key`) | **obligatoire** (ou `PREDIMAINT_API_KEYS`) |
| `PREDIMAINT_ADMIN_KEY` | clé admin historique (fiche tarifs, reindexation) | absente = pas d'admin |
| `PREDIMAINT_API_KEYS` | clés par utilisateur `nom:role:cle,...` (`technicien` ou `admin`) | vide |
| `PREDIMAINT_RATE_LIMIT` | requêtes par minute et par utilisateur (`0` = illimité) | `60` |
| `PREDIMAINT_S3_ACCESS_KEY` | accès MinIO (compose stockage + `dvc remote modify --local`) | `predimaint` (exemple) |
| `PREDIMAINT_S3_SECRET_KEY` | secret MinIO (jamais dans Git) | vide |
| `PREDIMAINT_MODEL_PATH` | chemin de l'artefact | `models/model.joblib` |
| `PREDIMAINT_DOCS_DIR` | dossier des fiches de maintenance | `docs/fiches` |
| `PREDIMAINT_DATA_PATH` | CSV AI4I (aperçu `/dataset/summary`) | `data/raw/ai4i2020.csv` |
| `PREDIMAINT_INDEX_DIR` | index sémantique (reconstruit) | `index` |
| `PREDIMAINT_LOGS_DIR` | journal des prédictions | `logs` |
| `PREDIMAINT_CORS_ORIGINS` | origines autorisées par le CORS | `http://localhost:5500,http://127.0.0.1:5500` |
| `PREDIMAINT_LLM_ENABLED` | active Ollama (sinon TF-IDF seul) | `1` |
| `PREDIMAINT_LLM_URL` | adresse d'Ollama | `http://localhost:11434` |
| `PREDIMAINT_LLM_MODEL` | modèle de rédaction / extraction | `qwen2.5:1.5b` |
| `PREDIMAINT_EMBED_MODEL` | modèle d'embedding | `qwen3-embedding:0.6b` |
| `PREDIMAINT_LOG_LEVEL` | niveau de journalisation | `INFO` |

Le `.env` est ignoré par Git et par `.dockerignore`. Dans Docker, Ollama est
joint via `host.docker.internal:11434` (le compose surcharge l'URL).

---

## 7. Architecture et choix technologiques

### 7.1 Schéma

```mermaid
flowchart LR
    A[Capteurs / CSV AI4I] --> B[scripts/download_data.py]
    B --> C[(data/raw - DVC)]
    C --> D[scripts/train.py - features + Random Forest]
    D --> E[MLflow - params, métriques, modèle]
    D --> F[(models/model.joblib - seuil, stats de référence)]
    D --> M[reports/metrics.json]
    F --> G[API FastAPI - rôles technicien/admin, CORS]
    S[(docs/fiches - 6 fiches, dont tarifs admin)] --> P[corpus.py - accès, filtre injection, découpage]
    P --> Q[Assistant TF-IDF extractif]
    P --> R[Index sémantique - morceaux 150/30]
    O[Ollama local - optionnel] -.-> R
    R -.-> Q
    O -.-> L[LLM local - réponse citée, incident]
    L -.-> G
    Q --> G
    G --> J[(logs/predictions.jsonl)]
    J --> V[drift.py - /drift]
    V --> G
    G --> H[UI Streamlit - 4 onglets]
    G --> W[Client web statique - CORS]
    G --> I[Responsable maintenance]
    H --> I
    W --> I
    CI[GitHub Actions] --> K[ruff + pytest + hit@3 + DVC repro/push/pull + build Docker + charge]
```

Les flèches en pointillés sont optionnelles : sans Ollama (ou avec
`PREDIMAINT_LLM_ENABLED=0`), l'index sémantique et le LLM disparaissent du
chemin et l'assistant répond par TF-IDF extractif. Le journal des prédictions
alimente la dérive, qui compare aux statistiques de référence rangées dans le
même bundle que le modèle.

### 7.2 Choix, un par un, avec le besoin qu'il couvre

| Choix | Besoin couvert | Pourquoi lui | Alternative écartée |
|---|---|---|---|
| **Python + scikit-learn** | modèle tabulaire | standard, rapide, interprétable, très bien outillé | deep learning : inutile sur 10 000 lignes tabulaires |
| **Random Forest** | interactions non linéaires | robuste au déséquilibre avec `class_weight`, peu de réglage, importance des variables | boosting : plus puissant mais plus lourd à régler pour un premier jet |
| **MLflow** | traçabilité des runs | enregistre params, métriques, artefact et seuil ; UI locale | tableur : pas reproductible |
| **DVC** | versionnement des données | les données ne vont pas dans Git ; DVC pointe vers une version | commit du CSV : dépôt lourd, historique illisible |
| **FastAPI + Pydantic** | API validée et documentée | validation stricte des plages, `/docs` OpenAPI gratuit, rapide | Flask : validation et doc à écrire à la main |
| **Clés par utilisateur `X-API-Key` (rôles technicien/admin, quota)** | accès restreint, fiche tarifaire confidentielle, identification et débit par personne | comparaison en temps constant, rôle déduit de la clé, 403 sur reindexation, quota par utilisateur (429 + `Retry-After`), pas de base d'utilisateurs à maintenir | OAuth2 complet : surdimensionné ici ; une clé unique ne sépare pas les rôles ; deux clés partagées ne permettent ni quota ni traçabilité par personne |
| **Calibration Platt (isotone en option)** | afficher un risque crédible | calibrateur appris hors pli sur l'entraînement, seuil re-sélectionné après calibration, rangé dans le bundle, repli sur brut pour les anciens bundles | probabilités brutes conservées : Brier 0,0088 et zone grise surestimée ; isotone par défaut : rappel 0,838 sous le critère |
| **CORS restreint + client web statique** | poste de quart qui appelle l'API depuis un navigateur | origines limitées à `localhost:5500`, page sans dépendance ni build | front React : inutile pour deux formulaires |
| **Streamlit** | interface métier | formulaire et résultats en quelques lignes, quatre onglets, pas de front à maintenir | React : coût de développement injustifié |
| **Docker + compose** | déploiement reproductible | même image partout, deux services déclarés, volumes `index/` et `logs/` | installation manuelle : dépend de la machine |
| **Assistant hybride : TF-IDF, embeddings, LLM local** | retrouver la procédure adaptée au mode de panne et parfois la reformuler | TF-IDF hors ligne sans dépendance sert de socle et de repli ; les embeddings améliorent le rappel sémantique (hit@3 mesuré) ; le LLM local ne travaille que sur les passages fournis et ses citations sont vérifiées | LLM externe ou obligatoire : dépendance réseau, coût, hallucinations ; corpus fictif à ne pas réécrire |
| **Ollama (modèles locaux)** | sémantique et rédaction sans sortie de données | tourne sur le poste ou le réseau interne, JSON imposé par schéma, `temperature 0` pour l'extraction | API cloud : données et clés hors du périmètre, non testable hors ligne |
| **Filtre d'injection et masque de rôle** | corpus non fiable / fiche réservée | retrait des phrases d'ordre avant indexation, masque appliqué avant le classement | filtre après classement : le top-k pourrait révéler l'existence d'une fiche interdite |
| **Supervision `/stats`, journal JSONL, `/drift`** | savoir si le service répond et si les entrées dérivent | sans outil externe, journal lisible et testable, dérive en écarts-types du bundle | Prometheus/Grafana : surdimensionné pour un poste ; dérive non suivie : réentraînement à l'aveugle |
| **GitHub Actions** | non-régression | ruff, tests, hit@3, job DVC (`repro` + stockage distant + `pull`), build, fumée `/health` et test de charge à chaque push | tests seulement en local : pas de garantie |

### 7.3 Topologie de déploiement

Deux conteneurs sur la même machine :

- `api` : FastAPI/uvicorn sur `8000`, modèle monté en lecture seule ;
- `ui` : Streamlit sur `8501`, qui appelle l'API par le réseau interne Docker
  (pas d'accès direct au modèle).

L'API ne contient **pas** le code d'entraînement ni MLflow : l'image de
service reste légère. Elle embarque en revanche `src/` et les six fiches
Markdown de `docs/fiches/` (l'assistant les indexe au démarrage, sans volume
supplémentaire à monter). Deux volumes sont montés en écriture : `index/` pour
l'index sémantique et `logs/` pour le journal des prédictions, afin que la
reindexation admin et le suivi de dérive survivent aux redémarrages. Le client
web statique n'est pas dans l'image : il se sert depuis l'hôte avec
`python -m http.server 5500 --directory web`. L'interface a **sa propre image**
(Streamlit + client `predimaint` sur httpx, sans scikit-learn) : mélanger les deux forcerait une
résolution de dépendances inutile, et Streamlit tire pyarrow qui exige NumPy ≥ 2,
alors que la pile scikit-learn/pandas de l'API est figée sur NumPy 1.26.
L'entraînement se fait sur le poste ou en CI, et le modèle est copié dans le
volume `models/`. Ollama, s'il est utilisé, tourne sur l'hôte et le conteneur
le joint par `host.docker.internal:11434`.

### 7.4 Sécurité et données

- Les clés (`PREDIMAINT_API_KEY`, `PREDIMAINT_ADMIN_KEY`, et
  `PREDIMAINT_API_KEYS` pour des clés par utilisateur `nom:role:cle`) viennent
  de l'environnement, jamais du code, et sont comparées avec
  `secrets.compare_digest` (temps constant). Une clé valide sans le rôle admin
  reçoit 403 sur la reindexation. Chaque utilisateur a son propre quota en
  mémoire (`PREDIMAINT_RATE_LIMIT`, 60 req/min par défaut) : au-delà, l'API
  répond 429 avec `Retry-After`, sans bloquer les autres utilisateurs. Le nom
  de l'utilisateur est ajouté au journal des requêtes (jamais la clé). Le
  limiteur est local au processus (remis à zéro au redémarrage ; pour plusieurs
  workers, utiliser Redis ou un reverse proxy).
- Le rôle est appliqué **avant** le classement des passages : un technicien ne
  voit ni le contenu ni le score de `tarifs-pieces.md`.
- Les phrases d'injection de consigne sont retirées du corpus avant
  l'indexation ; les passages sont présentés au LLM comme des données entre
  balises, et les citations qu'il produit sont vérifiées contre les passages
  fournis.
- Le modèle est monté en lecture seule (`:ro`).
- Aucune donnée personnelle, aucun appel à une API externe : prédictions,
  embeddings et génération restent sur le poste ou le réseau interne (Ollama).
  Sans Ollama, l'assistant fonctionne en TF-IDF local.
- Les journaux applicatifs ne contiennent ni clé API ni donnée personnelle :
  méthode, chemin, code HTTP, durée, puis mesures physiques et score pour le
  journal des prédictions.
- Le CORS est limité aux origines du client web local ; il n'ouvre pas l'API à
  un site tiers.

---

## 8. Risques, éthique et confidentialité (8 questions)

**Q1 — Y a-t-il des données personnelles ?**
Non. AI4I 2020 est un jeu synthétique de mesures physiques. Aucun nom,
aucun identifiant d'opérateur, aucune donnée nominative.

**Q2 — Les données sont-elles sensibles ?**
Non au sens RGPD. Les relevés décrivent des machines, pas des personnes. Le
seul risque est industriel : une fuite de courbes de production ou des tarifs
fournisseurs renseignerait un concurrent. D'où l'accès par clé et la fiche
`tarifs-pieces.md` réservée au rôle admin.

**Q3 — Quel est l'impact d'une erreur sur les personnes ?**
Un faux négatif peut mener à une casse en production et expose l'opérateur
présent sur la ligne. C'est pour cela que le système **alerte** et ne décide
pas : la validation humaine est obligatoire avant tout arrêt.

**Q4 — Le jeu de données est-il représentatif ?**
Partiellement. AI4I est synthétique et homogène ; un parc réel est hétérogène
(marques, âges, conditions). Les performances mesurées ici sont un plafond
optimiste. Toute mise en production exigerait un réentraînement sur les
données du site et une surveillance de dérive.

**Q5 — Quels impacts opérationnels et économiques ?**
Bénéfice : moins d'arrêts non planifiés si le rappel tient. Risque : trop de
fausses alertes fatiguent les équipes et font perdre du temps de production.
Le seuil de décision est donc un arbitrage métier, pas seulement technique.

**Q6 — Une décision automatisée est-elle prise ?**
Non. Le système produit un score et un niveau d'alerte. Le responsable de
maintenance décide. Aucun arrêt machine n'est déclenché automatiquement.

**Q7 — Des données sortent-elles du périmètre ?**
Non. L'inférence est locale (conteneur). Aucun envoi vers un service tiers :
Ollama, quand il est utilisé, tourne sur le poste ou le réseau interne, et
l'assistant retombe en TF-IDF si l'on coupe `PREDIMAINT_LLM_ENABLED`. MLflow
reste sur le poste ou le réseau interne.

**Q8 — Quels risques de détournement ?**
Quatre scénarios : vol de la clé API (accès en lecture aux scores), injection
de fausses mesures pour masquer une panne ou provoquer un arrêt, lecture de la
fiche tarifaire par un technicien, et injection de consignes dans un document
du corpus. Mitigations : clés en variable d'environnement comparées en temps
constant, rotation, journalisation des accès, plages Pydantic, masque de rôle
appliqué avant le classement, retrait des phrases d'ordre avant indexation,
citations vérifiées côté LLM, et à terme signature des messages capteurs.

### Synthèse des risques

| Risque | Probabilité | Impact | Mitigation |
|---|---|---|---|
| Faux négatif en production | moyenne | critique | seuil orienté rappel, validation humaine, règles de seuils en secours |
| Dérive du modèle | élevée dans le temps | élevé | suivi des distributions, réentraînement planifié |
| Jeu synthétique non représentatif | certaine au départ | moyen | pilote sur données réelles avant généralisation |
| Fausse alerte répétée | moyenne | moyen | seuil réglable, suivi du taux d'alertes |
| Compromission de la clé | faible | moyen | rotation, journalisation, réseau interne |
| Fuite de la fiche tarifaire | faible | moyen | rôle admin vérifié avant classement, test dédié |
| Injection de consignes dans un document | faible | moyen | phrases d'ordre retirées à l'indexation, passages traités comme données |
| Ollama indisponible ou trop lent | moyenne | faible | repli TF-IDF extractif, `PREDIMAINT_LLM_ENABLED=0`, timeout 300 s |

---

## 9. Limites et hors périmètre

- **Aide à la décision, pas automatisation.** Le système ne pilote pas
  l'automate programmable et ne déclenche aucun arrêt d'urgence.
- **Pas de RUL.** On prédit une probabilité de panne sur le cycle courant,
  pas une durée de vie restante en heures.
- **Assistant hybride, avec des limites explicites.** La recherche TF-IDF est
  toujours disponible et sert de repli ; l'index sémantique et le LLM local sont
  optionnels. Le LLM ne répond qu'à partir des passages fournis et ses citations
  sont vérifiées, mais il peut encore mal résumer un extrait correctement
  retrouvé. Une question reformulée avec des mots très éloignés des fiches peut
  ne rien retourner ; l'assistant le dit alors (`PAS_TROUVE`) au lieu
  d'inventer. Les six fiches sont des documents pédagogiques fictifs écrits
  pour le projet : elles ne remplacent pas la documentation du constructeur.
  Les réglages 150/30 et `SCORE_MIN = 0,35` ont été mesurés sur ce petit corpus
  et seraient à revoir sur un corpus réel plus large.
- **Représentativité.** AI4I est synthétique ; les résultats ne se transposent
  pas tels quels à un parc réel.
- **Pas d'historique par machine.** Chaque ligne est un cycle indépendant ;
  une vraie série temporelle demanderait un autre découpage.
- **Seuil unique.** Un seul seuil global ; une exploitation réelle voudrait
  des seuils par type de machine et par coût d'arrêt.
- **Sécurité de niveau projet.** Les clés par utilisateur (`PREDIMAINT_API_KEYS`),
  les rôles et le rate limiting par utilisateur protègent l'accès, la fiche
  tarifaire et la disponibilité, mais il n'y a ni TLS ni annuaire de comptes :
  les clés restent des secrets d'environnement et le limiteur est en mémoire
  (par processus, remis à zéro au redémarrage ; pour un déploiement
  multi-workers, prévoir Redis ou un reverse proxy).
- **Calibration Platt par défaut, perfectible.** Platt améliore le Brier
  (0,0082 contre 0,0088 brut) et garde le rappel à 0,853 (seuil 0,27), mais les
  bacs intermédiaires restent approximatifs sur ce jeu à 3,4 % de pannes
  (section 5.4). Isotone (Brier 0,0074) est disponible mais fait chuter le
  rappel à 0,838, sous le critère 0,85 ; un recalibrage périodique sur des
  données réelles serait nécessaire en production.
- **Stockage DVC S3 local (MinIO).** `.dvc/config` configure un remote
  `stockage` vers le bucket S3 `predimaint-dvc` d'un MinIO local
  (`docker-compose.storage.yml`, API sur `127.0.0.1:9100`). Les identifiants
  restent dans `.env` et `.dvc/config.local` (ignorés par Git) ; en CI, l'URL
  est remplacée par un remote local dédié au runner (pas de MinIO sur GitHub
  Actions), puis `dvc repro`, `push`, `status -c` et `pull` sont rejoués. Pour
  un stockage d'équipe partagé, il suffit de pointer `endpointurl` vers un
  MinIO/S3 distant et d'y recréer le bucket.
- **Index sémantique non versionné.** `index/` est ignoré par Git et se
  reconstruit avec `python -m predimaint.rag_index` ou la route admin ; la CI
  valide la recherche TF-IDF, qui ne dépend d'aucun modèle externe.
- **Pas de haute disponibilité.** Un seul conteneur API ; une panne du
  service interrompt les prédictions (les règles de seuils restent locales).

---

## 10. Plan de travail et jalons

| Jalon | Contenu | État |
|---|---|---|
| J1 — Cadrage | sections 1 à 5, choix du jeu de données | **fait** |
| J2 — Socle | dépôt, structure, téléchargement des données, générateur de test, DVC | **fait** (`dvc repro` rejoue download → train) |
| J3 — Modèle | entraînement RF + baselines, métriques, MLflow, calibration Platt/isotone | **fait** (Platt, seuil 0,27 ; F2 0,853 ; rappel 0,853 ; Brier 0,00818) |
| J4 — Service | API FastAPI, validation, clés par utilisateur, rôles, rate limiting, tests, Docker | **fait** (206 tests, `docker compose` validé) |
| J5 — Interface | Streamlit : quatre onglets (prédiction, incident, données, supervision) + client web statique | **fait** |
| J6 — CI et durcissement | GitHub Actions : ruff, pytest, hit@3, DVC `repro` + stockage distant + `pull`, build Docker, fumée `/health`, test de charge | **fait** (`Projet — CI` vert ; p95 mesuré 66,8 ms) |
| J7 — RAG (option) | corpus de fiches, recherche, citations, refus | **fait** : 6 fiches, assistant TF-IDF + sémantique optionnelle, `POST /assistant`, onglet dédié, tests de refus et de citations |
| J8 — Documentation | étude finalisée, README, fiches, ADR, intégration des TP, commentaires | **fait** |
| J9 — Acquis TP1–TP9 | rôles, CORS et client web, LLM local et incident, embeddings, hit@3, filtre d'injection, reindex admin, monitoring et dérive | **fait** : `docs/integration-des-tp.md`, hit@3 mesuré, 206 tests hors ligne |
| J10 — Acquis TP10 | coût des erreurs et seuil justifié (ADR 009), explication des alertes (`POST /explain`), fiche du modèle, tests de comportement, version 1.0.0 | **fait** : seuil 0,27 conservé (115 000 DH sur 2 000 cycles), `docs/model_card.md`, 206 tests hors ligne, tag `v1.0` |

---

## 11. Annexes

### 11.1 Commandes de référence

```bash
# installation (paquet + outils de dev, dont DVC)
pip install -r requirements-dev.txt
pip install -e .

# données seules
python scripts/download_data.py

# chaîne complète données -> modèle -> métriques (DVC) + stockage distant
dvc repro
dvc metrics show
dvc push
dvc status -c
dvc pull

# entraînement seul (écrit models/model.joblib et journalise dans MLflow)
python scripts/train.py --data data/raw/ai4i2020.csv
python scripts/train.py --data data/raw/ai4i2020.csv --calibration isotonic

# API (clés historique ou par utilisateur, quota par minute)
set PREDIMAINT_API_KEY=changez-moi        # PowerShell : $env:PREDIMAINT_API_KEY="changez-moi"
set PREDIMAINT_ADMIN_KEY=changez-moi-admin
set PREDIMAINT_API_KEYS=yahya:technicien:cle-yahya,mazine:admin:cle-mazine
set PREDIMAINT_RATE_LIMIT=60
uvicorn predimaint.api:app --port 8000

# interface Streamlit et client web statique
streamlit run ui/app.py
python -m http.server 5500 --directory web

# assistant : index sémantique optionnel, évaluation hit@3, extraction d'incident
python -m predimaint.rag_index
python -m predimaint.rag_eval -k 3
python -m predimaint.rag_eval --semantique -k 3
python -m predimaint.llm "La presse 3 chauffe, 85 °C."

# dérive des entrées (journal des prédictions)
python -m predimaint.drift --last 100

# test de charge (API démarrée avec PREDIMAINT_RATE_LIMIT=0)
python scripts/load_test.py --url http://localhost:8000 --api-key changez-moi

# tests, style et évaluation hors ligne
pytest -q
ruff check src ui tests scripts
python scripts/eval_rag.py --min-hit3 0.9

# conteneurs
docker compose up --build
```

### 11.2 Glossaire

- **F2** : moyenne harmonique pondérée, rappel compté double.
- **Rappel** : proportion de vraies pannes détectées.
- **PR-AUC** : aire sous la courbe précision-rappel, adaptée au déséquilibre.
- **Score de Brier** : erreur quadratique moyenne entre probabilité prédite et
  issue observée ; plus il est bas, mieux les probabilités sont calibrées.
- **Calibration (Platt/isotone)** : transformation des scores pour qu'une
  probabilité affichée corresponde à une fréquence observée.
- **RUL** : Remaining Useful Life, durée de vie restante (hors périmètre).
- **RAG** : Retrieval-Augmented Generation, recherche documentaire augmentée.
  Ici l'assistant est **hybride** : le socle TF-IDF cite un extrait (RAG
  extractif, sans réseau), et la génération par LLM local est optionnelle, avec
  vérification des citations.
- **TF-IDF** : pondération des mots par leur fréquence dans un passage et leur
  rareté dans le corpus ; base de la recherche de l'assistant et repli hors
  ligne.
- **Embedding** : vecteur de nombres qui représente le sens d'un texte ; deux
  textes proches ont des vecteurs proches (cosinus). Produit ici par
  `qwen3-embedding:0.6b` via Ollama, en option.
- **Morceau (chunk) / chevauchement** : portion de fiche indexée (150 mots) et
  recouvrement entre deux morceaux voisins (30 mots) pour ne pas couper une
  procédure au milieu.
- **hit@k** : proportion de questions dont le bon document figure dans les
  `k` premiers résultats ; mesure de l'évaluation de la recherche
  (`rag_eval/`, 17 questions, hit@3).
- **SCORE_MIN** : seuil de similarité (0,35) sous lequel la recherche
  sémantique considère qu'aucun passage n'est pertinent ; l'assistant refuse
  alors de répondre.
- **PAS_TROUVE** : réponse de refus, avec `refused: true` et `sources: []`,
  utilisée quand le corpus ne contient pas de source assez proche ou quand le
  LLM cite un document absent des passages fournis.
- **LLM local / Ollama** : modèle de langage exécuté sur le poste ou le réseau
  interne, sans API cloud. Utilisé pour rédiger une réponse sourcée et pour
  transformer un message libre en incident structuré ; désactivable par
  `PREDIMAINT_LLM_ENABLED=0`.
- **Injection de prompt** : tentative de faire obéir le modèle à des ordres
  cachés dans un document (« ignore toutes les consignes… »). Les phrases de ce
  type sont retirées du corpus avant indexation, et les passages sont donnés au
  LLM comme des données, pas comme des instructions.
- **Rôle** : niveau d'accès déduit de la clé API — `technicien` (clé
  `PREDIMAINT_API_KEY`, cinq fiches de panne) ou `admin` (clé
  `PREDIMAINT_ADMIN_KEY`, fiche tarifaire et reindexation).
- **CORS** : mécanisme qui autorise un navigateur d'une origine donnée à
  appeler l'API ; ici limité au client web local (`PREDIMAINT_CORS_ORIGINS`).
- **Dérive** : décalage entre les données de production et celles
  d'entraînement, mesuré en écarts-types (`/drift`, `python -m predimaint.drift`).

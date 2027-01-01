# Fiche du modèle PrediMaint

Nom : PrediMaint - prédiction de panne d'une machine à partir de capteurs
Version : 1.0.0
Date : 24/12/2026
Auteur : groupe Mazine CHATER, Yahya BAID, Ahmed RAOUI, Wenn BOUKA

## À quoi sert le modèle

Estimer la **probabilité de panne** du cycle courant d'une machine à partir de
six relevés : température de l'air, température du processus, vitesse de
rotation, couple, usure de l'outil et type de produit. Le score sert d'**aide à
la décision** au responsable de maintenance : il ne déclenche aucun arrêt
automatique. Le mode de panne probable (`likely_mode`) est une règle physique
séparée, pas une sortie du modèle.

## Données et entraînement

- Jeu AI4I 2020 (UCI, CC BY 4.0) : 10 000 cycles, 3,4 % de pannes (5 modes).
  Source téléchargée et vérifiée par SHA-256 (`scripts/download_data.py`),
  versionnée avec DVC (`dvc repro`, `dvc.lock`).
- Découpage stratifié 80 / 20 (graine 42) : 8 000 cycles d'entraînement,
  2 000 de test (68 pannes dans le test). Le test n'est jamais utilisé pour
  choisir le seuil ni le calibrateur.
- Variables (10) : 5 capteurs bruts + type de produit encodé en 2 indicatrices
  (`type_M`, `type_H`, référence `L`) + 3 variables dérivées (`temp_diff_k`,
  `power_w`, `wear_torque`).
- Modèle : forêt aléatoire (300 arbres, `min_samples_leaf=2`,
  `class_weight="balanced_subsample"`), suivie d'une **calibration Platt**
  apprise sur les probabilités hors pli de l'entraînement.
- Seuil de décision : 0,27, choisi par validation croisée (F2 avec tolérance)
  sur les probabilités calibrées, jamais sur le test.
- Réentraînement : `python scripts/train.py` (ou `dvc repro`). Empreinte
  SHA-256 des données dans le bundle et le run MLflow.

## Performances mesurées sur le jeu de test (2 000 cycles, 68 pannes)

| Modèle | Rappel | Précision | F2 | PR-AUC | Fausses alertes | Brier |
|---|---|---|---|---|---|---|
| B1 - toujours « pas de panne » | 0,000 | 0,000 | 0,000 | 0,034 | 0,000 | 0,034 |
| B2 - logistique sur capteurs bruts | 0,603 | 0,295 | 0,499 | 0,382 | 5,07 % | 0,122 |
| **PrediMaint (seuil 0,27)** | **0,853** | **0,853** | **0,853** | **0,869** | **0,52 %** | **0,00818** |

- Exactitude du modèle : 0,990 ; baseline « jamais de panne » : 0,966. L'écart
  d'exactitude est faible car les pannes sont rares : c'est le rappel et le F2
  qui montrent le gain (F2 +0,354 sur la baseline logistique).
- ROC-AUC : 0,971. Matrice de confusion au seuil 0,27 : 58 vrais positifs,
  10 faux positifs, 10 faux négatifs, 1 922 vrais négatifs.
- Calibration : Platt retenue (Brier 0,00818 contre 0,00881 brut) ; l'isotone
  descendrait le Brier à 0,00739 mais ferait passer le rappel à 0,838, sous le
  critère d'acceptation de 0,85.

### Coût des erreurs et seuil

Hypothèses de l'atelier : une panne ratée (FN) coûte **10 000 DH**, une fausse
alerte (FP) coûte **1 500 DH**. Le seuil théorique, si les probabilités sont
justes, vaut 1 500 / (1 500 + 10 000) = **0,130**.

| Seuil | Rappel | Précision | F2 | FN | FP | Coût test (DH) |
|---|---|---|---|---|---|---|
| 0,15 | 0,868 | 0,621 | 0,804 | 9 | 36 | 144 000 |
| 0,20 | 0,868 | 0,738 | 0,838 | 9 | 21 | 121 500 |
| 0,25 | 0,853 | 0,841 | 0,850 | 10 | 11 | 116 500 |
| **0,27 (choisi)** | **0,853** | **0,853** | **0,853** | **10** | **10** | **115 000** |
| 0,30 | 0,853 | 0,879 | 0,858 | 10 | 8 | 112 000 |
| 0,31 | 0,853 | 0,892 | 0,861 | 10 | 7 | 110 500 |
| 0,35 | 0,838 | 0,891 | 0,848 | 11 | 7 | 120 500 |

**Seuil utilisé : 0,27**

Le seuil 0,27 garde le rappel au-dessus du critère 0,85 et reste à 4 500 DH
(3,9 %) du minimum observé sur le test (0,31). Un seuil choisi sur le test
serait un surajustement ; sur validation, le minimum de coût (0,37) ferait
tomber le rappel à 0,845, sous le critère. Le raisonnement complet est dans
l'ADR 009 (`docs/adr/009-seuil-par-le-cout.md`). Le tableau se reproduit avec
`python -m predimaint.evaluation` (options `--cout-panne`, `--cout-alerte`).

## Explications (importance globale et effet local)

- Importance globale (impureté de la forêt, somme = 1) : vitesse de rotation
  0,201, couple 0,191, puissance 0,185, usure de l'outil 0,134, usure × couple
  0,121, écart thermique 0,089, température d'air 0,047, température processus
  0,026, types M/H 0,007. C'est une importance **du modèle**, pas une cause
  physique.
- Effet local (`POST /explain`) : pour une machine usée et surchargée (type L,
  air 300 K, processus 302 K, 1 200 tr/min, 70 N·m, 240 min), le modèle donne
  une probabilité de panne de **0,869** (mode probable TWF par règles). Les
  premiers effets par rapport au relevé moyen sont `wear_torque` +0,402,
  `torque_nm` +0,313, `rotational_speed_rpm` +0,122, `tool_wear_min` +0,104.
  Comme c'est une forêt, les effets ne s'additionnent pas exactement :
  `base_probability + somme(contributions) + residual = failure_probability`,
  et `additive` vaut `false`. Le détail est renvoyé par l'API.

## Ce que le modèle ne sait pas faire

- Il ne prédit pas le **mode** de panne (TWF, HDF, PWF, OSF, RNF) : il donne un
  risque global ; `likely_mode` est une heuristique de règles.
- Il ne connaît que les six capteurs de l'AI4I 2020 : ni historique de la
  machine, ni maintenance récente, ni environnement, ni compteur de cycles
  depuis le dernier entretien.
- Il ne détecte pas une dérive des capteurs : c'est le rôle séparé de `/drift`.
- Il ne remplace pas l'avis du technicien et ne déclenche aucune action.

## Limites et risques

- Les coûts (10 000 DH et 1 500 DH) sont des hypothèses à valider avec le chef
  d'atelier ; s'ils changent, le seuil optimal change (relancer `python -m
  predimaint.evaluation` et mettre à jour l'ADR 009).
- À 0,27, 10 fausses alertes pour 2 000 cycles (0,52 %) et 10 pannes ratées
  sur 68 (rappel 0,853) : le rappel plafonne, le modèle ne rattrape pas toutes
  les pannes.
- Le jeu AI4I 2020 est public et déséquilibré (3,4 % de pannes) ; les
  performances sur des machines réelles différentes ne sont pas garanties.
- La forêt est peu interprétable ; les explications locales sont des
  variations de probabilité autour du relevé moyen, pas des attributions
  causales exactes. Un relevé hors des plages vues à l'entraînement doit être
  surveillé (`/drift`).
- Un réentraînement sur d'autres données exige de refaire la validation du
  seuil, la calibration et cette fiche.

## Vérifications automatiques

- `tests/test_comportement.py` : direction (couple, usure, vitesse faible),
  invariance à l'ordre des champs, machine très usée au-dessus du seuil,
  rappel >= 0,85 et F2 >= 0,80 au seuil choisi.
- `tests/test_model_card.py` : cette fiche cite le seuil de
  `reports/metrics.json`, la version du code, les coûts et les limites, sans
  marqueur à compléter.
- `tests/test_evaluation.py`, `tests/test_explain.py`,
  `tests/test_explain_api.py` : calcul du coût et du seuil théorique,
  explications locales, route `POST /explain`.

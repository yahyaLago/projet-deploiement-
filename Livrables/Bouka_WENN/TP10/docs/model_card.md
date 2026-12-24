# Fiche du modèle MaintAI

Version : 1.0.0
Date : 24/12/2026
Auteur : Wenn Bouka (G1 5IADATA Moulay Youssef)

## Usage prévu

Donner à un technicien la probabilité qu'une machine tombe en panne, à partir de quatre relevés : température
(`temperature_c`), vibration (`vibration_mm_s`), charge (`load_pct`) et heures de fonctionnement (`runtime_hours`).
C'est une **aide à la décision** : une alerte demande une vérification, elle n'arrête aucune machine toute seule.

## Données et modèle

- 5 000 relevés synthétiques (`python -m maintai.dataset`), 13,6 % de pannes ; 4 000 pour l'entraînement,
  1 000 pour le test (136 pannes), découpe stratifiée, graine 42.
- `StandardScaler` puis `LogisticRegression` (`python -m maintai.train`).

## Performances sur le jeu de test

**Seuil utilisé : 0,15**

| Seuil | Rappel | Précision | F1 | Pannes ratées (FN) | Fausses alertes (FP) | Coût (DH) |
|---|---|---|---|---|---|---|
| 0,15 (choisi, le moins cher) | 0,875 | 0,500 | 0,636 | 17 | 119 | 348 500 |
| 0,30 (ancien seuil) | 0,750 | 0,622 | 0,680 | 34 | 62 | 433 000 |
| 0,35 (meilleur F1) | 0,721 | 0,649 | 0,683 | 38 | 53 | 459 500 |

- Coûts retenus : une panne ratée 10 000 DH, une fausse alerte 1 500 DH. Seuil théorique : 1 500 / 11 500 = 0,130.
- Exactitude 0,864, exactement celle d'un modèle qui ne prédit jamais de panne (rappel 0) : elle ne dit rien ici.

## Explications

- Importance globale (coefficients standardisés) : vibration +2,164, température +1,370, charge +1,248,
  heures +0,718.
- Pour un relevé, `POST /v1/explain` donne la base (−3,728) et la contribution de chaque variable ;
  base + contributions = logit, et probabilité = 1 / (1 + e^−logit). Exemple : 72,5 °C, 6,1 mm/s, 85 %, 15 000 h
  donne −3,728 + 3,125 + 1,733 + 1,313 + 0,619 = 3,062, soit 0,9553.
- Ces chiffres décrivent ce que le modèle a appris, pas la cause physique de la panne.

## Ce que le modèle ne sait pas faire

- Dire quel organe va lâcher : il donne un risque global, pas un type de panne.
- Tenir compte de l'historique de la machine, de la dernière maintenance ou de l'environnement.
- Garantir ces chiffres sur de vraies machines : il n'a vu que des données synthétiques.
- Remarquer qu'un relevé sort des plages vues à l'entraînement : c'est le rôle du suivi de dérive.

## Limites et risques

- À 0,15, **une alerte sur deux est fausse** (précision 0,500). C'est le prix pour ne rater que 17 pannes sur 136 ;
  les techniciens doivent le savoir, sinon ils finiront par ignorer les alertes.
- Les coûts sont des hypothèses. S'ils changent, relancer `python -m maintai.evaluation`, puis mettre à jour
  `MAINTAI_THRESHOLD`, l'ADR 009 et cette fiche.
- Modèle linéaire : pas d'interaction entre variables, pas d'effet de seuil. Probabilités non calibrées.
- Le seuil a été choisi sur le même jeu de test que celui qui le mesure : le chiffre de coût est un peu optimiste.

## Vérifications automatiques

`tests/test_comportement.py` (sens de chaque variable, ordre des champs, machine très usée, rappel ≥ 0,85 au seuil
choisi) et `tests/test_model_card.py` (cette fiche donne le seuil et la version du code).

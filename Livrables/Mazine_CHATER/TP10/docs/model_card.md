# Fiche du modèle MaintAI

Nom : MaintAI - prédiction de panne à partir de relevés de capteurs
Version : 1.0.0
Date : 24/12/2026
Auteur : Mazine CHATER (groupe Yahya BAID, Ahmed RAOUI, Wenn BOUKA, Mazine CHATER)

## À quoi sert le modèle

Donner la probabilité de panne d'une machine à partir de quatre relevés :
température (`temperature_c`), vibration (`vibration_mm_s`), charge (`load_pct`)
et heures de fonctionnement (`runtime_hours`). Le score sert d'**aide à la
décision** : il ne déclenche aucun arrêt automatique.

## Données et entraînement

- Jeu de données synthétique de 5 000 relevés (`python -m maintai.dataset`),
  taux de panne 13,6 %, coupé en 4 000 relevés d'entraînement et 1 000 de test
  (même proportion de pannes des deux côtés grâce à `stratify`).
- Modèle : régression logistique sur variables standardisées (`StandardScaler`
  puis `LogisticRegression`, `C = 1.0`, graine 42).
- Réentraînement : `python -m maintai.train` ; le seuil par défaut est dans
  `maintai/config.py` (`MAINTAI_THRESHOLD`).

## Performances mesurées sur le jeu de test

| Seuil | Rappel | Précision | F1 | Coût total (DH) |
|---|---|---|---|---|
| 0,15 (choisi) | 0,875 | 0,500 | 0,636 | 348 500 |
| 0,30 | 0,750 | 0,622 | 0,680 | 433 000 |
| 0,35 (meilleur F1) | 0,721 | 0,649 | 0,683 | 459 500 |

- Matrice de confusion au seuil choisi : 119 vrais positifs, 119 faux positifs,
  17 faux négatifs, 745 vrais négatifs.
- Baseline « toujours pas de panne » : exactitude 0,864, rappel 0,000. Le modèle
  a la même exactitude mais rappelle 0,875 des pannes : l'exactitude seule ne
  prouve donc rien quand les pannes sont rares.
- Coûts retenus pour l'atelier : une panne ratée coûte 10 000 DH, une fausse
  alerte coûte 1 500 DH. Le seuil théorique est
  1 500 / (1 500 + 10 000) = 0,130 ; le seuil le moins cher mesuré est 0,15.

**Seuil utilisé : 0,15**

## Explication des alertes

- Variables qui comptent globalement (coefficients standardisés) :
  `vibration_mm_s` (+2,164), `temperature_c` (+1,370), `load_pct` (+1,248),
  `runtime_hours` (+0,718).
- Pour un relevé, `base + somme des contributions = logit`, et
  `probabilité = 1 / (1 + exp(-logit))`. Exemple avec 72,5 °C, 6,1 mm/s, 85 %
  et 15 000 h : -3,728 + 3,125 + 1,733 + 1,313 + 0,619 = 3,062, soit 0,9553.
- Ces explications décrivent le **modèle**, pas la cause physique d'une panne.
  Une vibration élevée fait monter le score parce que le modèle l'a appris sur
  ces données, pas parce qu'elle prouve à elle seule une défaillance.

## Ce que le modèle ne sait pas faire

- Il ne prédit pas le **mode** de panne (TWF, HDF, PWF, OSF, RNF) : il donne
  seulement un risque global.
- Il ne connaît que les quatre variables du contrat d'entrée ; il ignore
  l'historique de la machine, la maintenance récente et l'environnement.
- Il est entraîné sur des données synthétiques : ses chiffres ne sont pas une
  garantie sur des données réelles d'atelier.
- Il ne détecte pas une dérive des relevés : un relevé hors des plages vues à
  l'entraînement doit être surveillé séparément.
- Il ne remplace pas l'avis du technicien et ne déclenche aucune action.

## Limites et risques

- Les coûts (10 000 DH et 1 500 DH) sont des hypothèses à valider avec le chef
  d'atelier ; s'ils changent, le seuil optimal change.
- La précision de 0,500 au seuil 0,15 signifie qu'une alerte sur deux est une
  fausse alerte : c'est le prix accepté pour ne laisser passer que 12,5 % des
  pannes (17 sur 136).
- Le modèle est linéaire : il ne capte pas les interactions entre variables ni
  les effets de seuil.
- Les probabilités ne sont pas calibrées dans cette version ; une probabilité
  affichée doit être lue comme un ordre de grandeur.
- Un réentraînement sur d'autres données exige de refaire le choix du seuil par
  le coût et de mettre à jour cette fiche.

## Vérifications automatiques

- `tests/test_comportement.py` : direction (augmenter un capteur augmente le
  risque), invariance à l'ordre des champs, machine très usée au-dessus du
  seuil, qualité minimale au seuil choisi.
- `tests/test_model_card.py` : cette fiche cite le même seuil et la même version
  que le code, sans marqueur à compléter.
- `tests/test_evaluation.py`, `tests/test_explain.py`,
  `tests/test_explain_api.py` : calculs du seuil, explications exactes et route
  `POST /v1/explain`.

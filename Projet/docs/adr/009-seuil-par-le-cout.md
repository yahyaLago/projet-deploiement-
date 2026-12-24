# ADR 009 : seuil d'alerte justifié par le coût des erreurs

Date : 24/12/2026 - Auteurs : groupe Mazine CHATER, Yahya BAID, Ahmed RAOUI,
Wenn BOUKA

## Contexte

PrediMaint utilise un seuil d'alerte de 0,27, choisi au TP5 par validation
croisée sur le F2 (les probabilités sont calibrées par Platt, ADR 004). Le TP10
demande de ne plus juger le seuil à l'œil mais de donner un **prix aux
erreurs** : une panne ratée (faux négatif, FN) arrête la production, une fausse
alerte (faux positif, FP) immobilise la machine pour une vérification inutile.
Le chef d'atelier retient **10 000 DH par panne ratée** et **1 500 DH par
fausse alerte**. Le F2 compte les deux erreurs presque à égalité : il ne suffit
plus pour choisir le seuil.

Si les probabilités sont justes, alerter vaut la peine quand
`p × 10 000 > (1 - p) × 1 500`, soit `p > 1 500 / 11 500 = 0,130`. Le seuil
théorique est donc **0,130**, très bas : mieux vaut beaucoup de fausses alertes
qu'une panne ratée.

## Options étudiées et mesures

### Validation croisée de l'entraînement (8 000 cycles, 271 pannes)

Probabilités calibrées hors pli (le test n'est pas touché) :

| Seuil | Rappel | FN | FP | Coût validation (DH) |
|---|---|---|---|---|
| 0,27 | 0,849 | 41 | 49 | 483 500 |
| 0,28 | 0,849 | 41 | 47 | 480 500 |
| 0,35 | 0,845 | 42 | 31 | 466 500 |
| 0,37 | 0,845 | 42 | 29 | 463 500 |

- Le **minimum de coût** de validation est à 0,37 (463 500 DH), mais il fait
  tomber le rappel à **0,845**, sous le critère d'acceptation de 0,85 fixé
  dans l'étude de conception.
- Le seuil 0,27 tient ce critère sur le jeu de test (0,853). Entre 0,27 et
  0,28, le nombre de FN est identique (41) et le coût baisse de 3 000 DH
  (0,6 % sur 8 000 cycles) : c'est du bruit de validation, pas une raison
  suffisante pour changer un seuil de production sans nouvelle campagne de
  mesure.

### Jeu de test isolé (2 000 cycles, 68 pannes)

Tableau produit par `python -m predimaint.evaluation` (grille de 0,05 en 0,05,
complétée par un balayage fin autour de 0,27) :

| Seuil | Rappel | Précision | F2 | FN | FP | Coût test (DH) |
|---|---|---|---|---|---|---|
| 0,15 | 0,868 | 0,621 | 0,804 | 9 | 36 | 144 000 |
| 0,20 | 0,868 | 0,738 | 0,838 | 9 | 21 | 121 500 |
| 0,25 | 0,853 | 0,841 | 0,850 | 10 | 11 | 116 500 |
| **0,27 (actuel)** | **0,853** | **0,853** | **0,853** | **10** | **10** | **115 000** |
| 0,30 | 0,853 | 0,879 | 0,858 | 10 | 8 | 112 000 |
| 0,31 | 0,853 | 0,892 | 0,861 | 10 | 7 | 110 500 |
| 0,35 | 0,838 | 0,891 | 0,848 | 11 | 7 | 120 500 |

- Le seuil du meilleur F1 ou F2 n'est pas forcément le moins cher (il compte
  les deux erreurs presque à égalité). Ici, sur le test, 0,31 se trouve être à
  la fois le coût minimal (110 500 DH) et le meilleur F2 (0,861), mais ce
  classement est observé **sur le test** et ne doit pas servir à choisir le
  seuil.
- À 0,27 : 10 × 10 000 + 10 × 1 500 = **115 000 DH** pour 2 000 cycles, soit
  57,5 DH par cycle. L'écart avec le minimum observé (0,31) n'est que de
  4 500 DH (3,9 %), soit 3 fausses alertes sur 2 000 cycles.

## Décision

**Nous conservons le seuil 0,27** dans le bundle de production et dans
`reports/metrics.json`.

1. Il est choisi uniquement sur la validation (procédure du TP5), pas sur le
   test ; le sélectionner à 0,31 sur le test serait un surajustement.
2. Il respecte le critère d'acceptation rappel >= 0,85 (0,853 mesuré) et F2
   >= 0,80 (0,853 mesuré) ; le minimum de coût de validation (0,37) les casse
   (rappel 0,845).
3. Le calcul par le coût confirme que le seuil doit être **bas** (théorique
   0,130), loin de 0,5 et de l'ancien réglage « à l'œil » ; 0,27 coûte
   115 000 DH contre 144 000 DH à 0,15 et 120 500 DH à 0,35.
4. Passer à 0,28 ne changerait rien aux pannes ratées et économiserait
   3 000 DH sur la validation : ce sera à réévaluer au prochain
   réentraînement, sur de nouvelles données de validation.

Si le chef d'atelier révise les coûts (par exemple 5 000 DH la panne et
2 000 DH la fausse alerte), il faut relancer
`python -m predimaint.evaluation --cout-panne ... --cout-alerte ...`, mettre à
jour cet ADR et la fiche `docs/model_card.md`.

## Conséquences

- À l'atelier, sur 2 000 cycles : 68 alertes (58 vraies pannes + 10 fausses
  alertes) et 10 pannes non détectées sur 68 ; taux de fausses alertes 0,52 %.
- Le seuil théorique 0,130 et le seuil retenu 0,27 supposent des probabilités
  bien calibrées (Platt, Brier 0,00818) ; si la calibration change, refaire le
  calcul.
- Le test de comportement `tests/test_comportement.py::test_qualite_minimale_au_seuil_choisi`
  protège le critère rappel >= 0,85 et F2 >= 0,80 dans la CI ; le job
  `pipeline-dvc` vérifie `metrics.json` (`calibration == platt`,
  `recall >= 0.85`, `f2 >= 0.80`, `threshold > 0`).
- L'évaluation est reproductible hors ligne sur un modèle synthétique :
  `python -m predimaint.evaluation --synthetic`, et sur le jeu réel par défaut
  dès que `data/raw/ai4i2020.csv` et `models/model.joblib` existent.

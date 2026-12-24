# ADR 009 : le seuil d'alerte choisi par le coût

Date : 24/12/2026 · Auteurs : Yahya BAID

## Contexte
Le chef d'atelier subit trop de pannes imprévues. Une panne ratée coûte 10 000 DH, une fausse alerte
1 500 DH. Le seuil de 0,3 (ADR 004) avait été choisi à l'œil, sans tenir compte de cet écart.

## Options étudiées
Mesures sur les 1 000 relevés de test (136 pannes), avec `python -m maintai.evaluation` :

| Option | Alertes | Pannes ratées | Fausses alertes | Rappel | Précision | F1 | Coût (DH) |
|---|---|---|---|---|---|---|---|
| 1. Garder 0,30 | 164 | 34 | 62 | 0,750 | 0,622 | 0,680 | 433 000 |
| 2. Meilleur F1 : 0,35 | 151 | 38 | 53 | 0,721 | 0,649 | 0,683 | 459 500 |
| 3. Le moins cher : 0,15 | 238 | 17 | 119 | 0,875 | 0,500 | 0,636 | **348 500** |

1. **0,30** : rien à changer, mais une panne sur quatre passe inaperçue.
2. **0,35** : le meilleur F1, mais le F1 compte les deux erreurs comme si elles coûtaient pareil.
   C'est l'option la plus chère des trois.
3. **0,15** : deux fois moins de pannes ratées qu'à 0,30, au prix d'une alerte sur deux pour rien.

Le seuil théorique, 1 500 / (1 500 + 10 000) = 0,13, confirme l'ordre de grandeur.

## Décision
Le seuil par défaut passe à **0,15** dans `maintai/config.py`. Il coûte 84 500 DH de moins que 0,30
pour 1 000 relevés, et il répond à la demande de l'atelier : moins de pannes imprévues.

## Conséquences
- L'atelier reçoit 238 alertes au lieu de 164 pour 1 000 relevés, et la moitié sont fausses. Il faut le
  dire aux équipes avant la mise en service, sinon elles cesseront de regarder les alertes.
- 17 pannes sur 136 passent encore : les rondes de maintenance restent nécessaires.
- Le seuil dépend des deux coûts. S'ils changent, relancer `python -m maintai.evaluation --cout-panne … --cout-alerte …`.
- Limite : le seuil est choisi et mesuré sur le même jeu de test, donc le coût annoncé est un peu optimiste.
  Entre 0,10 et 0,20 le coût varie peu (348 500 à 364 000 DH) : le choix exact n'est pas critique.
- Le seuil est écrit dans `model_info.json` à l'entraînement : après un changement, réentraîner.

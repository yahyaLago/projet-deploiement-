# ADR 009 : le seuil d'alerte choisi par le coût des erreurs (0,15)

Date : 24/12/2026 · Auteur : Wenn Bouka (G1 5IADATA Moulay Youssef)

## Contexte
Le seuil de 0,30 venait d'un compromis rappel/précision fait à l'œil. Or les deux erreurs n'ont pas le même prix :
une panne ratée arrête la production, une fausse alerte coûte une vérification. Hypothèse de l'atelier :
**10 000 DH par panne ratée (FN)**, **1 500 DH par fausse alerte (FP)**, soit un rapport de 6,7.

## Mesures
`python -m maintai.evaluation`, jeu de test de 1 000 relevés dont 136 pannes :

| Option | Rappel | Précision | F1 | FN | FP | Coût (DH) |
|---|---|---|---|---|---|---|
| Garder 0,30 | 0,750 | 0,622 | 0,680 | 34 | 62 | 433 000 |
| Meilleur F1 : 0,35 | 0,721 | 0,649 | 0,683 | 38 | 53 | 459 500 |
| Le moins cher : 0,15 | 0,875 | 0,500 | 0,636 | 17 | 119 | 348 500 |

Le seuil théorique, si les probabilités étaient exactes, vaut 1 500 / (1 500 + 10 000) = 0,130 ; parmi les seuils
testés (pas de 0,05), le plus proche, 0,15, est aussi le moins cher. 0,10 coûte 354 500 DH : le minimum est plat.

## Décision
`MAINTAI_THRESHOLD` vaut **0,15** par défaut (`maintai/config.py`), et le modèle est réentraîné avec ce seuil.
À coût égal, `meilleur_seuil` garde le plus haut, pour ne pas alerter davantage sans rien gagner.

## Conséquences
- Pour 1 000 cycles : 238 alertes au lieu de 164, mais 17 pannes ratées au lieu de 34. Économie de 84 500 DH
  par rapport à 0,30 (−19,5 %) et de 111 000 DH par rapport au meilleur F1.
- Une alerte sur deux est fausse : à annoncer aux techniciens.
- Le choix dépend des coûts et des données : à refaire s'ils changent. Il a été pris sur le jeu de test lui-même ;
  un jeu de validation séparé donnerait un chiffre de coût plus honnête.
- `test_qualite_minimale_au_seuil_choisi` (rappel ≥ 0,85) fait échouer la CI si quelqu'un remet un seuil trop haut.

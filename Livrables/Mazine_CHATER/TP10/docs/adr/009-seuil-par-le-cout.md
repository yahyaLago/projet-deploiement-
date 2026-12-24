# ADR 009 : seuil d'alerte choisi par le coût

Date : 24/12/2026 - Auteurs : Mazine CHATER (groupe Yahya BAID, Ahmed RAOUI,
Wenn BOUKA, Mazine CHATER)

## Contexte

L'ancien seuil d'alerte, 0,30, avait été choisi à l'œil sur le compromis
rappel / précision. Le chef d'atelier demande maintenant ce que les erreurs
coûtent réellement : une panne ratée arrête la production, une fausse alerte
immobilise la machine pour une vérification inutile. Les deux erreurs n'ont
pas le même prix, alors le F1 - qui les compte à égalité - ne suffit pas pour
choisir le seuil.

## Options étudiées

Les coûts de l'atelier sont fixés à **10 000 DH pour une panne ratée (FN)** et
**1 500 DH pour une fausse alerte (FP)**. Mesures sur le jeu de test (1 000
relevés, 136 pannes) :

1. **Seuil 0,30 (ancien défaut)** : rappel 0,750, précision 0,622, F1 0,680.
   102 VP, 62 FP, 34 FN. Coût = 34 × 10 000 + 62 × 1 500 = **433 000 DH**.
2. **Seuil du meilleur F1, 0,35** : rappel 0,721, précision 0,649, F1 0,683.
   98 VP, 53 FP, 38 FN. Coût = 38 × 10 000 + 53 × 1 500 = **459 500 DH**.
   Il optimise une moyenne qui traite une panne ratée et une fausse alerte
   comme deux erreurs équivalentes.
3. **Seuil le moins cher, 0,15** : rappel 0,875, précision 0,500, F1 0,636.
   119 VP, 119 FP, 17 FN. Coût = 17 × 10 000 + 119 × 1 500 = **348 500 DH**.
   Le seuil théorique, si les probabilités sont justes, vaut
   1 500 / (1 500 + 10 000) = **0,130** ; le tableau des seuils (pas de 0,05)
   donne 0,15 comme minimum de coût.

## Décision

Nous retenons le **seuil 0,15**, écrit comme défaut dans `maintai/config.py`
(`MAINTAI_THRESHOLD = "0.15"`). C'est le seuil qui minimise le coût total sur
le jeu de test, et il est cohérent avec le seuil théorique 0,130. À coût égal,
le plus haut des seuils est gardé pour éviter les alertes inutiles.

## Conséquences

- Pour l'atelier : sur 1 000 cycles, 238 alertes sont émises (119 vraies
  pannes + 119 fausses alertes) et 17 pannes seulement passent entre les
  mailles, contre 34 avec l'ancien seuil 0,30. Le coût baisse de 84 500 DH par
  rapport à 0,30, soit environ 19,5 % d'économie sur cet échantillon.
- Le rappel monte à 0,875 (critère minimal 0,85 tenu), mais la précision tombe
  à 0,500 : une alerte sur deux est une fausse alerte. Les techniciens doivent
  le savoir avant de recevoir ces alertes.
- Le seuil dépend des coûts : si le prix d'une panne ou d'une fausse alerte
  change, il faut refaire `python -m maintai.evaluation` et mettre à jour cet
  ADR et la fiche du modèle.
- Le test de comportement `test_qualite_minimale_au_seuil_choisi` protège ce
  choix : avec un seuil trop haut, il échoue dans la CI.

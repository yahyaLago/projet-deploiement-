# Fiche du modèle : MaintAI, prédiction de panne

Version : 1.0.0 · Date : 24/12/2026 · Équipe : Yahya BAID, Ahmed RAOUI, Wenn BOUKA, Mazine CHATER

## Ce que fait le modèle
Il reçoit un relevé de quatre capteurs et rend une probabilité de panne, avec une alerte si elle atteint le seuil.
C'est une régression logistique sur variables standardisées (scikit-learn). Un technicien décide de la suite.

## Données
5 000 relevés **synthétiques** (`python -m maintai.dataset`, graine 42), pas de mesures d'atelier.

- `temperature_c` : température du moteur (°C)
- `vibration_mm_s` : vitesse de vibration (mm/s)
- `load_pct` : charge (% de la capacité nominale)
- `runtime_hours` : heures de fonctionnement cumulées

Cible : `failure`, 13,6 % de pannes. Découpage : 4 000 relevés pour l'entraînement, 1 000 pour le test (136 pannes),
avec la même proportion de pannes.

## Performances

| Sur les 1 000 relevés de test | MaintAI au seuil 0,15 | « Jamais de panne » |
|---|---|---|
| Rappel | 0,875 | 0,000 |
| Précision | 0,500 | 0,000 |
| F1 | 0,636 | 0,000 |
| Exactitude | 0,864 | 0,864 |

L'exactitude est la même que celle de la méthode « jamais de panne » : elle ne permet pas de juger le modèle.

## Seuil d'alerte
Seuil utilisé : 0,15

Il est choisi par le coût (ADR 009) : 10 000 DH par panne ratée, 1 500 DH par fausse alerte. Pour 1 000 relevés, il coûte
348 500 DH, contre 433 000 DH à l'ancien seuil 0,30, et donne 238 alertes : 119 vraies pannes et 119 fausses alertes.

## Ce qui compte pour le modèle
Le même ordre par les coefficients et par permutation : vibration (2,164 ; 0,519), température (1,370 ; 0,171),
charge (1,248 ; 0,162), heures (0,718 ; 0,055). `POST /v1/explain` donne la part de chaque variable dans une alerte.

## Limites
- Données inventées : ces chiffres ne disent rien d'un atelier réel. Il faut réentraîner et remesurer sur de vrais relevés.
- 17 pannes sur 136 sont ratées, et une alerte sur deux est fausse.
- Quatre variables seulement : ni type de machine, ni historique de maintenance, ni évolution dans le temps.
- Hors des plages d'entraînement (par exemple au-delà de 20 000 h), le modèle extrapole sans prévenir.
- L'explication décrit le modèle, pas la cause physique d'une panne.

## Usage prévu
Aider l'équipe de maintenance à choisir quelles machines inspecter en premier. Il ne doit pas servir à arrêter une machine
automatiquement, ni à déclarer une machine sûre, ni à remplacer les rondes et les consignes de sécurité.

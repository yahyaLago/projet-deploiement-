# ADR 007 : taille des morceaux de l'index (60 mots, chevauchement 15)

Date : 10/12/2026 · Auteurs : Wenn Bouka, Yahya Baid (G1 5IADATA Moulay Youssef)

## Contexte
La recherche par le sens découpe les 17 documents de `corpus/` en morceaux, puis rend les 3 plus proches d'une question.
En séance 11, le LLM (`qwen2.5:1.5b`, sur un portable sans carte graphique) lira ces 3 morceaux pour répondre :
il faut que la bonne réponse soit parmi eux (hit@3), sans lui donner trop de texte à lire, car chaque mot lu coûte du temps.

## Options étudiées
Mesures sur les 15 questions de `rag_eval/questions.jsonl`, modèle d'embedding `qwen3-embedding:0.6b` :

| Taille, chevauchement | Morceaux | Index (s) | hit@1 | hit@3 | Mots lus par le LLM (k = 3) |
|---|---|---|---|---|---|
| 30, 10 | 118 | 94 | 0,53 | 0,80 | ~90 |
| 60, 15 | 55 | 83 | 0,60 | 0,87 | ~180 |
| 150, 30 | 22 | 62 | 0,67 | 0,87 | ~450 |

1. **30 mots** : morceaux précis, mais une idée est souvent coupée en deux (« 6 bar », « graissage » de la presse 3 perdus) : le pire hit@3 (0,80) et le pire hit@1.
2. **60 mots** : même hit@3 que 150 mots (0,87), pour 2,5 fois moins de texte à lire par le LLM.
3. **150 mots** : le meilleur hit@1 (0,67), car un morceau couvre presque un document entier ; mais un morceau mélange plusieurs sujets (le manuel d'atelier) et le LLM devrait lire environ 450 mots par question.

## Décision
**60 mots, chevauchement 15** (la valeur par défaut). La séance 11 utilise les 3 premiers morceaux : c'est hit@3 qui compte, et
60 et 150 mots font jeu égal (0,87). À score égal, 60 mots donne au LLM local 2,5 fois moins de texte, donc des réponses plus rapides
et un contexte moins encombré de passages hors sujet.

## Conséquences
- Facilite : des réponses plus rapides en séance 11 ; un passage cité court, que le technicien peut relire.
- Rend plus difficile : 2 questions sur 15 restent ratées (la presse « brûlante », la vidange de la presse hydraulique) ; le premier morceau n'est le bon que 6 fois sur 10, le LLM doit donc lire les trois.
- À surveiller : refaire la mesure quand le corpus grossit (de vraies notices sont plus longues) ou si l'on change de modèle d'embedding ;
  il faut alors reconstruire l'index, car index et questions doivent utiliser le même modèle.

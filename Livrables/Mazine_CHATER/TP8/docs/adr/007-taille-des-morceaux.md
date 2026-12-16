# ADR 007 : taille des morceaux de l'index (150 mots, chevauchement 30)

Date : 16/12/2026 · Auteur : Mazine Chater (G1 5IADATA Moulay Youssef)

## Contexte

La recherche par le sens découpe les 17 documents de `corpus/` en morceaux,
puis rend les 3 plus proches d'une question. En séance suivante, le LLM
(`qwen2.5:1.5b`, sur un portable sans carte graphique) lira ces 3 morceaux
pour répondre : il faut que la bonne réponse soit parmi eux (hit@3), sans lui
donner trop de texte à lire, car chaque mot lu coûte du temps.

## Options étudiées

Mesures réelles sur les 15 questions de `rag_eval/questions.jsonl`, modèle
d'embedding `qwen3-embedding:0.6b`, script `python -m scripts.mesure_rag` :

| Taille, chevauchement | Morceaux | Index (s) | hit@1 | hit@3 | Mots lus par le LLM (k = 3) |
|---|---|---|---|---|---|
| 30, 10 | 128 | 130,2 | 0,80 | 0,93 | ~90 |
| 60, 15 | 58 | 7,7 | 0,87 | 0,93 | ~180 |
| 150, 30 | 24 | 6,6 | 0,87 | **1,00** | ~450 |

La première construction (30 mots) inclut le chargement du modèle d'embedding
dans Ollama (environ 2 minutes) ; les deux suivantes profitent du modèle déjà
chargé. Les mots lus sont une estimation : 3 morceaux × la taille, sans
compter les morceaux de fin de document plus courts.

## Décision

**150 mots, chevauchement 30** : c'est le réglage par défaut de
`maintai.rag.index`. C'est la seule taille qui retrouve le bon document pour
les 15 questions (hit@3 = 1,00), et son hit@1 est identique à celui de 60 mots
(0,87) et meilleur que celui de 30 mots (0,80). Le coût est un prompt plus
long (~450 mots au lieu de ~180), encore raisonnable pour `qwen2.5:1.5b` sur
CPU. La question critique « Le moteur de la presse est brûlant, faut-il
l'arrêter ? » est justement celle que 30 et 60 mots ratent : pour un
assistant de maintenance, mieux vaut lire un peu plus de texte que manquer un
risque de surchauffe.

Si la latence devenait gênante en production, 60 mots est le repli naturel :
deux fois moins de texte, pour un seul document raté sur 15.

## Conséquences

- Les morceaux contiennent presque tout un document court : une idée et sa
  décision (seuil, température, procédure) restent ensemble.
- Le chevauchement de 30 mots évite de couper une phrase importante entre deux
  morceaux voisins.
- L'index ne contient que 24 vecteurs : chaque question calcule un seul
  vecteur, puis un produit matriciel donne tous les cosinus.
- Si le corpus grandit ou si le modèle d'embedding change, il faut reconstruire
  l'index (`python -m maintai.rag.index`) et refaire la mesure.

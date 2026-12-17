# ADR 007 : taille des morceaux de l'index (150 mots, chevauchement 30)

Date : 17/12/2026 · Auteurs : Mazine CHATER (groupe G1 : Yahya BAID, Ahmed RAOUI, Wenn BOUKA, Mazine CHATER)

## Contexte

La recherche par le sens découpe les 17 documents de `corpus/` en morceaux, calcule un vecteur
pour chacun avec `qwen3-embedding:0.6b`, puis rend les 3 morceaux les plus proches d'une question
(cosinus). En séance 11, le LLM `qwen2.5:1.5b` lira ces 3 morceaux pour répondre : il faut que la
bonne réponse soit parmi eux (hit@3), de préférence en tête (hit@1), sans lui donner trop de texte
à lire (chaque mot lu coûte du temps sur un PC sans carte graphique). Il faut donc choisir la
taille des morceaux et le chevauchement.

## Options étudiées

Mesures réelles sur les 15 questions de `rag_eval/questions.jsonl` (`python -m maintai.rag.index`
puis `python -m maintai.rag.evaluate`, et `-k 1`), avec `qwen3-embedding:0.6b` sur Ollama local.
Durée = construction de l'index avec le modèle déjà chargé (le premier chargement d'Ollama a pris
environ deux minutes) ; un `evaluate` complet prend environ 40 s car chaque question est un appel
d'embedding séparé.

| Taille, chevauchement | Morceaux | Index (s) | hit@1 | hit@3 |
|---|---|---|---|---|
| 30, 10 | 118 | 7,0 | 0,53 (8/15) | 0,73 (11/15) |
| 30, 10 + titre du document | 118 | 6,7 | 0,60 (9/15) | 0,93 (14/15) |
| 60, 15 | 55 | 4,7 | 0,60 (9/15) | 0,87 (13/15) |
| 60, 15 + titre du document | 55 | 5,1 | 0,67 (10/15) | **0,93 (14/15)** |
| **150, 30** | **22** | **4,3** | **0,67 (10/15)** | **0,87 (13/15)** |

La variante « + titre » est une mesure de l'exercice 5 (`exos/mesurer_rag.py`) : chaque morceau est
précédé de la première ligne du document sans `#`. Elle améliore le hit@3, mais elle n'est pas
dans le code de production ; elle déplace aussi le classement en hit@1 (à 60 mots, elle fait
gagner 3 questions et en fait perdre 2 : courroie C1, pompe P4, à cause des mots du titre répétés
dans tous les morceaux du même document).

Comparaison avec une recherche sans embeddings (`exos/outils.py::chercher_mots` : nombre de mots
de plus de 3 lettres en commun) :

| Taille | hit@1 mots | hit@3 mots | hit@1 embeddings | hit@3 embeddings |
|---|---|---|---|---|
| 30 | 0,33 | 0,53 | 0,53 | 0,73 |
| 60 | 0,40 | 0,73 | 0,60 | 0,87 |
| 150 | 0,40 | 0,93 (14/15) | 0,67 | 0,87 (13/15) |

La recherche par les mots rattrape les embeddings en hit@3 à 150 mots (les grands morceaux
contiennent le vocabulaire exact des questions) mais reste très loin en hit@1 (6/15 contre 10/15) et
rate les questions formulées avec d'autres mots (« brûlant » au lieu de « surchauffe »).

## Décision

**150 mots, chevauchement 30.** C'est la taille qui donne le meilleur **hit@1** (0,67, 10/15), à
égalité avec la variante 60 + titre ; son **hit@3** (0,87, 13/15) est à égalité avec 60 sans titre
et juste derrière 60 + titre (0,93), mais sans toucher au code d'indexation. Elle produit le moins
de morceaux (22), donc l'index le plus rapide à construire (4,3 s) et à parcourir. Pour un
assistant de maintenance, arriver à la bonne réponse dès le premier morceau compte : le LLM reçoit
3 morceaux, et 150 mots lui donnent le paragraphe complet (seuil, procédure) au lieu d'une phrase
coupée. Les valeurs par défaut de `decouper`, `construire_index` et de la ligne de commande ont été
passées à 150/30 ; le TP9 reprend aussi 150/30 par défaut.

Les deux questions encore ratées en hit@3 à 150 mots le sont pour la même raison : le découpage
coupe une section entre deux morceaux. « Où faut-il jeter les chiffons pleins d'huile ? » rend
`manuel_atelier.md` (0,436) mais le morceau commence à « les poubelles ordinaires… » ; la phrase du
« fût rouge » est dans le morceau précédent. « Quand a-t-on changé la courroie du compresseur C1 ? »
rend `registre_maintenance_2025.md` (0,574) mais sans la date « 14 avril », située dans le morceau
voisin. Un découpage par phrases/paragraphes ou un score hybride mots + sens corrigerait ces cas ;
ce n'est pas retenu ici pour rester simple.

## Conséquences

- L'index ne contient que 22 vecteurs de 1024 nombres : chaque question calcule un seul vecteur,
  puis un produit matriciel donne tous les cosinus instantanément.
- Le chevauchement de 30 mots (20 %) évite de couper une phrase importante entre deux morceaux
  voisins, sans trop dupliquer le texte.
- Le LLM reçoit environ 3 × 150 = 450 mots par question : acceptable pour `qwen2.5:1.5b` sur CPU
  (réponse en quelques secondes une fois le modèle chargé).
- Une question qui tombe entre deux morceaux (chiffons, courroie C1) rate encore : à surveiller
  dans les évaluations, avec l'idée d'un découpage par paragraphes ou d'un score hybride.
- Si le corpus grandit ou si le modèle d'embedding change, il faut reconstruire l'index
  (`python -m maintai.rag.index`) et refaire la mesure.

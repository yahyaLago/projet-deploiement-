# ADR 008 : réponses et citations de l'assistant (k = 3, seuil 0,35, sources vérifiées)

Date : 17/12/2026 · Auteur : Wenn Bouka (G1 5IADATA Moulay Youssef)

## Contexte
L'assistant répond aux techniciens à partir des 18 documents de `corpus/`, avec un petit modèle local (`qwen2.5:1.5b`).
Une réponse inventée peut coûter une machine : il faut décider combien de morceaux lui donner, à partir de quel score,
comment il cite ses sources, et ce qu'il répond quand les documents ne disent rien.

## Mesures
Sur les 20 questions de `rag_eval/` (15 dans le corpus, 5 hors corpus), avec Ollama sur mon PC :

<!-- mesures -->
*(à mesurer : `python scripts/mesures.py`)*
<!-- /mesures -->

Pour comparaison, les mesures du polycopié de la séance 11 : 10 réponses justes, 3 fausses mais citées et 2 abandons sur les
15 ; 4 « Je ne trouve pas » sur les 5 ; meilleur cosinus de 0,415 à 0,733 dans le corpus, de 0,198 à 0,616 hors corpus.

## Options étudiées
1. **Seuil haut (0,45)** : écarte plus de questions hors corpus, mais le polycopié mesure 2 bonnes questions perdues.
2. **Seuil bas (0,35)** : juste sous la plus faible bonne question (0,415). Il n'écarte que les questions sans rapport.
3. **Pas de seuil** : le LLM est appelé même pour la capitale du Maroc : plus lent, et une occasion de plus d'inventer.
4. **Sources libres, écrites par le LLM** : il peut citer un document qui n'existe pas.
5. **Sources vérifiées par le code** : seules restent celles des morceaux réellement donnés.

## Décision
- **k = 3** : c'est hit@3 qui a été mesuré à l'ADR 007 (13 questions sur 15), et trois morceaux de 150 mots restent lisibles
  par un petit modèle sans carte graphique.
- **SCORE_MIN = 0,35** : les cosinus des deux familles se chevauchent, aucun seuil ne les sépare. Le seuil écarte l'évident ;
  la règle 2 de la consigne fait le reste.
- **Citations** : un champ `sources` **obligatoire** dans le schéma JSON (noms de fichiers). Le code retire les doublons et
  toute source qui ne fait pas partie des morceaux donnés.
- **Rien de pertinent** : la réponse est exactement « Je ne trouve pas la réponse dans les documents. », sans source, dans
  quatre cas : aucun morceau au-dessus du seuil (le LLM n'est pas appelé), JSON invalide, aucune source vérifiable, ou le LLM
  le dit lui-même.

## Conséquences
- Facilite : le technicien peut ouvrir le document cité ; une question sans rapport obtient vite sa réponse.
- Rend plus difficile : une bonne réponse dont le modèle oublie la source devient « Je ne trouve pas ».
- Ne garantit pas : la vérité. Une source citée prouve que le document a été donné au modèle, pas que la phrase est juste.
- À surveiller : refaire les mesures si le corpus, le modèle ou la taille des morceaux change ; 20 questions, c'est peu.

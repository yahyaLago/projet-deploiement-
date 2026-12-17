# Compte rendu · TP8, partie 1 : un LLM dans MaintAI, et la recherche par le sens

**Groupe :** Yahya BAID, Ahmed RAOUI, Wenn BOUKA, Mazine CHATER  ·  **Membres :** Mazine CHATER  ·  **Date :** 17/12/2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP8.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `TP/TP8`)

Sortie de `ollama list` (les deux modèles) :

```
NAME                    ID              SIZE      MODIFIED
qwen2.5:1.5b            65ec06548149    986 MB    37 hours ago
qwen3-embedding:0.6b    ac6da0dfba84    639 MB    37 hours ago
```

(`qwen3:4b-instruct` et `qwen2.5-coder:7b` sont aussi installés sur le PC mais ne servent pas ici.)

Dernière ligne de `python -m pytest` avant d'écrire le moindre code :

```
17 failed, 56 passed
```

Après le code et les exercices (`pytest -q -p no:warnings` dans `Livrables/Mazine_CHATER/TP8`) :

```
79 passed in 71.10s (0:01:11)
```

`ruff check maintai tests ui exos` : `All checks passed!` (le workflow racine a un job `tp8` dédié qui refait ces trois étapes : lint, entraînement, pytest hors ligne).

## 2. Sprint 1 : du message du technicien à un incident vérifié

**Prédiction.** Sur les 5 messages de `messages.txt`, combien de réponses du LLM seront valides **sans** le schéma imposé ? Et avec ?

Sans : **1 ou 2 sur 5** (je m'attends à du JSON entouré de balises Markdown ```json ou à des noms de champs approximatifs).  ·  Avec : **5 sur 5** (le décodage contraint par le schéma impose les clés, les types et les valeurs autorisées).

**Mesuré.** Sans schéma : **0 sur 5** valides telles quelles (exercice 2 : le modèle entoure toujours le JSON de ```json et met `symptom`/`urgency` en anglais sur 4 messages ; après simple retrait des backticks, toujours 0/5). Avec le schéma `Incident` : **5 sur 5** valides, mais 17 champs justes sur 20 seulement (exercice 1).

Votre classe `Incident` et votre fonction `extraire_incident` :

```python
class Incident(BaseModel):
    """Le formulaire que le LLM doit remplir."""

    machine: str
    symptome: Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
    urgence: int = Field(ge=1, le=3)                                    # 1 faible, 3 arrêt immédiat
    temperature_c: float | None = Field(default=None, ge=-20, le=150)   # si le message la donne


def extraire_incident(message: str, llm: LLM) -> Incident:
    """Demande au LLM de remplir le formulaire ; vérifie ; renvoie l'erreur une fois ; abandonne."""
    consigne = (
        "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
        f"avec les champs machine, symptome, urgence (1 à 3), temperature_c.\n\n{message}"
    )
    for _ in range(2):                                      # au plus deux essais
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)       # lit ET vérifie
        except ValidationError as err:
            consigne += (
                f"\n\nRéponse invalide : {err.errors()[0]['msg']}. "
                "Corrige-la et réponds uniquement avec le JSON."
            )
    raise ValueError("Le LLM n'a pas produit de JSON valide")
```

En service, `python -m maintai.llm` appelle `extraire_incident(message, ollama_incident)`, où `ollama_incident(consigne)` passe `schema=Incident.model_json_schema()` à Ollama (`format` dans `/api/chat`). Le timeout HTTP est de 300 s pour le premier chargement du modèle sur un PC sans carte graphique.

Sortie de `python -m maintai.llm "..."` pour deux messages, et le temps de réponse :

```
$ python -m maintai.llm la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin
(6.6 s)
{"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}

$ python -m maintai.llm convoyeur 4 à l'arrêt complet, la ligne est bloquée
(3.5 s)
{"machine": "Convoyeur 4", "symptome": "arret", "urgence": 3, "temperature_c": null}
```

Les deux sorties sont valides ; le premier appel paie le chargement du modèle (6,6 s), le second prend 3,5 s.

Un incident **valide mais faux** que vous avez obtenu : le message, la réponse, et ce qui est faux.

Message 3 : « fuite d'huile sous le tour T1, la flaque grandit, j'ai arrêté la machine ». Réponse du LLM :

```json
{"machine": "T1", "symptome": "fuite", "urgence": 2, "temperature_c": null}
```

Forme parfaitement valide pour Pydantic (bonne machine, bon symptôme, urgence dans 1..3), mais le fond est faux : la flaque grandit et la machine est arrêtée, l'urgence devrait être 3 ; le modèle met 2 dès que le message ne contient pas d'ordre explicite. Autre exemple : « la presse 3 chauffe, 85 °C, et vibre fort » donne `symptome: "vibration"` et perd `surchauffe` (le formulaire n'accepte qu'un seul symptôme).

## 3. Sprint 2 : chercher par le sens

**Prédiction.** Avec des morceaux de 30 mots, puis de 150 mots : lequel aura le meilleur hit@3 ? le meilleur hit@1 ? Pourquoi ?

Je prédis que **150 mots aura le meilleur hit@3** : un morceau de 150 mots contient presque tout un paragraphe ou une procédure, donc la phrase qui répond a moins de chances d'être coupée entre deux morceaux. Pour le **hit@1**, je pense que 30 mots pourrait être plus précis (moins de sujets mélangés dans un même morceau), mais je m'attends quand même à ce que 150 mots gagne les deux, car les questions du jeu portent sur des documents et des notions entiers ; 30 mots perd trop de contexte (nom de la machine, début de la phrase).

**Mesuré : 150 mots gagne bien les deux** — hit@1 0,67 contre 0,53 ; hit@3 0,87 contre 0,73. La prédiction est confirmée, y compris pour le hit@1. (Mesure complémentaire à 60/15 dans `EXERCICES.md` et `docs/adr/007-taille-des-morceaux.md` : 55 morceaux, hit@1 0,60, hit@3 0,87.)

Vos fonctions `decouper` et `chercher` :

```python
def decouper(texte: str, taille: int = 150, chevauchement: int = 30) -> list[str]:
    """Des morceaux de `taille` mots ; deux morceaux voisins partagent `chevauchement` mots."""
    if not 0 <= chevauchement < taille:
        raise ValueError("Il faut 0 <= chevauchement < taille")
    mots = texte.split()
    pas = taille - chevauchement
    # La borne s'arrête dès que le dernier morceau atteint la fin : aucun mot n'est perdu.
    return [" ".join(mots[i:i + taille]) for i in range(0, max(len(mots) - chevauchement, 1), pas)]


def chercher(question: str, index: Index, embed: Embedder, k: int = 3) -> list[dict]:
    """Les k morceaux les plus proches de la question, du plus proche au moins proche."""
    q = normaliser(embed([question]))[0]              # le vecteur de la question, longueur 1
    scores = index.vecteurs @ q                       # un cosinus par morceau, d'un seul coup
    meilleurs = np.argsort(scores)[::-1][:k]          # du plus grand au plus petit
    return [
        {
            "source": index.morceaux[i]["source"],
            "texte": index.morceaux[i]["texte"],
            "score": round(float(scores[i]), 3),
        }
        for i in meilleurs
    ]
```

> Les fonctions ci-dessus sont celles du kit ; les valeurs par défaut de `decouper`, `construire_index` et de la ligne de commande ont été passées à **150 mots / chevauchement 30** après l'ADR 007 (décision ci-dessous). Les tests passent les tailles explicitement.

Sorties de `python -m maintai.rag.index` et `python -m maintai.rag.evaluate` (et `-k 1`) pour vos deux tailles :

```
$ python -m maintai.rag.index --taille 30 --chevauchement 10
118 morceaux de 30 mots (chevauchement 10), vecteurs de 1024 nombres, 6 s -> ...\TP8\index

$ python -m maintai.rag.evaluate
hit@3 = 0.73 (11/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Tous les combien faut-il vidanger l'huile de la presse hydraulique ?
  ratée : Pourquoi la presse 3 est-elle tombée en panne en 2024 ?
  ratée : Quelle pression doit-on avoir aux prises d'air de l'atelier ?

$ python -m maintai.rag.evaluate -k 1
hit@1 = 0.53 (8/15 questions)
  ratée : Que faire si la vibration dépasse 15 mm/s ?
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Tous les combien faut-il vidanger l'huile de la presse hydraulique ?
  ratée : Quelles sont les étapes pour mettre une machine en sécurité avant de la réparer ?
  ratée : Pourquoi la presse 3 est-elle tombée en panne en 2024 ?
  ratée : Quelle pression doit-on avoir aux prises d'air de l'atelier ?
  ratée : Combien de temps faut-il pour recharger un chariot élévateur ?
```

```
$ python -m maintai.rag.index --taille 150 --chevauchement 30
22 morceaux de 150 mots (chevauchement 30), vecteurs de 1024 nombres, 4 s -> ...\TP8\index

$ python -m maintai.rag.evaluate
hit@3 = 0.87 (13/15 questions)
  ratée : Où faut-il jeter les chiffons pleins d'huile ?
  ratée : Quand a-t-on changé la courroie du compresseur C1 ?

$ python -m maintai.rag.evaluate -k 1
hit@1 = 0.67 (10/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Le compresseur fait un bruit de métal quand il démarre, d'où ça vient ?
  ratée : Que se passe-t-il si la pompe tourne sans eau ?
  ratée : Où faut-il jeter les chiffons pleins d'huile ?
  ratée : Quand a-t-on changé la courroie du compresseur C1 ?
```

Chaque `evaluate` met environ 40 s : il calcule le vecteur de chacune des 15 questions par un appel séparé à Ollama.

| Taille, chevauchement | Morceaux | Durée de l'index (s) | hit@1 | hit@3 |
|---|---|---|---|---|
| 30, 10 | 118 | 6 | 0,53 (8/15) | 0,73 (11/15) |
| 60, 15 (mesure en plus, `EXERCICES.md`) | 55 | 4,7 | 0,60 (9/15) | 0,87 (13/15) |
| 150, 30 | 22 | 4 | **0,67 (10/15)** | **0,87 (13/15)** |

Une question ratée : quel morceau la recherche a-t-elle rendu à la place, et pourquoi selon vous ?

Question « Où faut-il jeter les chiffons pleins d'huile ? » (ratée en hit@3 et hit@1 à 150 mots). Voici ce que `python -m maintai.rag.index --question "Où faut-il jeter les chiffons pleins d'huile ?"` renvoie :

```
0.436  manuel_atelier.md          les poubelles ordinaires. Les huiles usagées sont vidées dans la cuve ...
0.368  procedure_lubrification.md # Procédure : lubrification des roulements Un roulement mal graissé ch...
0.347  notice_tour.md             # Notice : tour à commande numérique TN-400 (tours T1 et T2) ## Descri...
```

Le morceau rendu n° 1 vient bien du bon document (`manuel_atelier.md`), mais il commence à « les poubelles ordinaires. Les huiles usagées sont vidées dans la cuve… ». La phrase qui répond — « Les chiffons et absorbants souillés d'huile vont dans le fût rouge du local technique, jamais dans les poubelles ordinaires. » — est dans le **morceau précédent** : le découpage de 150 mots a coupé la section « Déchets » entre « …jamais dans » et « les poubelles ordinaires… ». Le vecteur du morceau rendu parle de déchets, de poubelles et d'huiles usagées, donc il est proche de la question, mais il ne contient pas « fût rouge » ; le test `est_trouve` exige que le morceau rendu contienne la réponse attendue et le déclare donc raté. Même cause pour « Quand a-t-on changé la courroie du compresseur C1 ? » : le registre est n° 1 (0,574) mais le morceau rendu commence à « d'entraînement, détendue et fissurée ; bruit au démarrage disparu… » et la date « 14 avril » est dans le morceau voisin.

## 4. Décision : l'ADR 007 « taille des morceaux »

ADR rédigé dans `docs/adr/007-taille-des-morceaux.md` avec nos mesures réelles (30/10, 60/15, 150/30, recherche par mots, effet du titre) : **150 mots, chevauchement 30** retenu (meilleur hit@1 : 0,67 ; hit@3 0,87 à égalité avec 60/15 ; 22 morceaux seulement, index en 4 s). Les valeurs par défaut du code TP8 ont été alignées sur ce choix.

## 5. Questions de compréhension

1. Pourquoi `extraire_incident` reçoit-elle le LLM en paramètre ? Que se passerait-il dans la CI de GitHub sinon ?
   Pour pouvoir **injecter n'importe quel LLM** : en service, `ollama_incident` (vrai appel HTTP à Ollama) ; dans les tests, `faux_llm` (une fonction Python qui renvoie un texte fixé). Dans la CI GitHub, il n'y a ni serveur Ollama, ni modèle `qwen2.5:1.5b`, ni réseau autorisé vers le PC local : un appel réel échouerait (`ConnectError` sur `localhost:11434`) ou téléchargerait 986 Mo à chaque job. Avec le paramètre, les tests de `extraire_incident` sont rapides, hors ligne et déterministes.
2. Votre test `test_une_reponse_invalide_est_renvoyee_une_fois_avec_l_erreur` passe. Prouve-t-il que le vrai modèle corrige ses erreurs ?
   **Non.** Le test utilise un faux LLM qui renvoie d'abord une réponse invalide puis une réponse valide écrites à l'avance : il vérifie seulement que le code rappelle le LLM une fois, ajoute le message contenant l'erreur Pydantic, puis s'arrête (ou lève `ValueError` après deux échecs). Il ne dit rien du vrai modèle. Mesuré à l'exercice 2 : sans schéma, après le message de correction le vrai modèle continue de mettre des backticks et des clés anglaises ; 0/5 réponses valides. Ce qui garantit la forme en service, c'est le **schéma imposé** par `format`, pas la capacité du modèle à se corriger.
3. Pourquoi faut-il le même modèle d'embedding pour l'index et pour les questions ?
   Parce que chaque modèle d'embedding définit son propre espace vectoriel (et sa dimension : 1024 pour `qwen3-embedding:0.6b`). Les vecteurs de l'index et le vecteur de la question doivent vivre dans **le même espace** pour que le produit scalaire (cosinus) ait un sens. Avec un autre modèle, les dimensions peuvent différer (erreur de multiplication) ou, à dimension égale, les directions ne sont pas comparables : les scores deviennent aléatoires. Si on change de modèle d'embedding, il faut reconstruire l'index.
4. Un score de 0,40 entre une question et un morceau : est-ce une bonne correspondance ?
   **Pas en soi.** Le cosinus n'a pas d'échelle universelle : cela dépend du modèle et du corpus. Dans nos mesures, les meilleures questions du corpus vont de 0,415 à 0,733 et les questions hors corpus de 0,197 à 0,616 : 0,40 peut être le bas d'une bonne question comme le haut d'une question sans rapport. Un score de 0,40 dit seulement « ce morceau est classé parmi les plus proches », pas « il contient la réponse ». Exemple mesuré : « Où faut-il jeter les chiffons pleins d'huile ? » obtient 0,436 sur un morceau qui ne contient pas la réponse. C'est pourquoi on fixe un seuil à partir de mesures (0,35 dans le TP9) et qu'on vérifie les sources.

## 6. Le rendu Git

Branche, commits, lien de la pull request, état de la CI (verte ?) :

Travail poussé **directement sur `main`** dans le dépôt partagé du groupe `https://github.com/yahyaLago/projet-deploiement-` (pas de PR séparée, comme pour les TP précédents de Mazine). Commits : `dbb1d73` « TP8 : vrai kit, exercices et compte rendu » et `be7376b` « TP9 : assistant RAG, rôles et défense contre l'injection » (voir `git log --oneline -3`). La CI est le workflow racine `.github/workflows/ci.yml` : jobs `test` et `image` (TP7), `tp8` (ruff, entraînement, `pytest` hors ligne dans `Livrables/Mazine_CHATER/TP8`) et `tp9` (même chose dans `Livrables/Mazine_CHATER/TP9`). Sur le run GitHub Actions `50058072679` du commit `be7376b`, les **quatre jobs sont verts** : `test` OK, `image` OK, `tp8` OK (79 tests), `tp9` OK (102 tests).

## 7. Ce qui reste flou

- **Effet du titre en hit@1 :** à 60 mots, ajouter le titre fait gagner 3 questions en 1re place mais en fait perdre 2 (courroie C1, pompe P4), car il ajoute des mots communs à tous les morceaux du même document. Un titre plus court ou un poids plus faible du titre serait à tester ; nous ne l'avons pas intégré au code (seulement mesuré dans `exos/mesurer_rag.py`).
- **Découpage à l'intérieur des expressions :** le découpage par nombre de mots coupe « Toutes les 4 000 heures » en « Toutes les 4 / 000 heures » et sépare la réponse « fût rouge » du mot « chiffons ». Un découpage par paragraphes ou par phrases éviterait ces coupures ; à 150 mots, 2 questions sur 15 échouent pour cette raison.
- **Lenteur de `evaluate` (~40 s) :** chaque question appelle Ollama `embed` séparément (15 allers-retours). On pourrait envoyer les 15 questions en un seul appel (`input` accepte une liste) pour mesurer plus vite, mais le kit garde `chercher` question par question.
- **Recherche par mots à 150 mots :** elle obtient hit@3 = 0,93 (14/15), mieux que les embeddings (13/15), mais hit@1 = 0,40 (6/15) ; un score hybride mots + sens n'a pas été implémenté.
- **Exercice 8 sur deux PC :** un seul PC était disponible ; la mesure à 3 élèves simultanés a été faite en localhost (3 threads). L'ouverture réseau (`OLLAMA_HOST=0.0.0.0`) et la mesure depuis un vrai second PC restent à faire en classe.
- **Ancien run du tag `v0.5.0` (TP7) :** il était rouge (`permission_denied: write_package`) faute de droits sur le paquet `ghcr.io/yahyalago/maintai`. Le push des TP8/TP9 est vert sur le job `image`, mais le tag `v0.5.0` n'a pas été relancé (nous n'avons pas forcé le tag) ; ce point reste à voir avec Yahya.

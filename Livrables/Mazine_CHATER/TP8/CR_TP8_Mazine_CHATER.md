# Compte rendu · TP8, partie 1 : un LLM dans MaintAI, et la recherche par le sens

**Groupe :** G1 5IADATA Moulay Youssef · **Membre :** Mazine CHATER · **Date :** 16/12/2026

> Remarque de départ : le kit de départ `TP/TP8` (corpus fourni, `messages.txt`,
> `rag_eval/questions.jsonl`) n'était ni dans le dépôt ni dans les fichiers
> partagés. Pour livrer un TP8 complet et exécutable, le corpus de 17 fiches,
> les 15 questions de référence et les 5 messages ont été écrits de façon
> cohérente avec le sujet. **Toutes les mesures ci-dessous sont réelles**,
> exécutées sur ce corpus avec Ollama et les deux modèles demandés.

---

## 1. Mise en place (dans `Livrables/Mazine_CHATER/TP8`)

Sortie de `ollama list` (les deux modèles du TP sont présents, ainsi que deux
autres modèles déjà installés sur le PC) :

```
PS C:\Users\mazin> ollama list
NAME                    ID              SIZE      MODIFIED
qwen2.5:1.5b            65ec06548149    986 MB    11 minutes ago
qwen3-embedding:0.6b    ac6da0dfba84    639 MB    13 minutes ago
qwen3:4b-instruct       0edcdef34593    2.5 GB    2 months ago
qwen2.5-coder:7b        dae161e27b0e    4.7 GB    4 months ago
```

![ollama list](docs/captures/ollama_list.png)

Dernière ligne de `python -m pytest` après avoir écrit le code et les tests du TP8 :

```
40 passed in 1.37s
```

(Le kit de départ n'étant pas disponible, il n'y avait pas de tests fournis à
lancer « avant d'écrire le moindre code » ; les 40 tests du livrable sont
tous hors ligne et passent en moins de 3 secondes.)

## 2. Sprint 1 : du message du technicien à un incident vérifié

**Prédiction.** Sur les 5 messages de `messages.txt`, combien de réponses du
LLM seront valides **sans** le schéma imposé ? Et avec ?

Sans : 0/5 (le petit modèle encadre son JSON de ```` ```json ```` et écrit
souvent les clés en anglais `symptom` / `urgency`, donc `model_validate_json`
échoue) · Avec : 5/5 (le schéma imposé par Ollama garantit la forme).

**Mesuré :** sans schéma **0/5**, avec schéma **5/5**. La prédiction est
confirmée. Le détail des 5 réponses est dans `reports/sprint1.json` :

| Message | Sans schéma (brut) | Avec schéma (validé) |
|---|---|---|
| la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin | ```` ```json ```` + `symptome` en texte libre | `{"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}` |
| pompe P7 un peu chaude (62 degrés) mais tourne normalement | clés `symptom` / `urgency`, symptôme `chaude` hors liste | `{"machine": "Pompe P7", "symptome": "autre", "urgence": 2, "temperature_c": 62.0}` |
| fuite d'huile sous la presse hydraulique, ça coule au sol près du flexible | clés anglaises, symptôme `fuite d'huile` hors liste | `{"machine": "Presse hydraulique", "symptome": "fuite", "urgence": 2, "temperature_c": null}` |
| le convoyeur C2 fait un bruit bizarre et siffle quand il démarre | clés anglaises, symptôme `bruit bizarre et sifflement` hors liste | `{"machine": "C2", "symptome": "bruit", "urgence": 2, "temperature_c": null}` |
| urgence : le moteur du compresseur C1 est à l'arrêt, le disjoncteur a sauté | clés anglaises, symptôme `Moteur arrêté` hors liste | `{"machine": "Compresseur C1", "symptome": "vibration", "urgence": 3, "temperature_c": null}` |

Votre classe `Incident` et votre fonction `extraire_incident` :

```python
class Incident(BaseModel):
    """Le formulaire que le LLM doit remplir. Pydantic vérifie la forme, pas la vérité."""

    machine: str
    symptome: Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
    urgence: int = Field(ge=1, le=3)
    temperature_c: float | None = Field(default=None, ge=-20, le=150)


def extraire_incident(message: str, llm: LLM) -> Incident:
    """Demande au LLM de remplir le formulaire ; vérifie ; renvoie l'erreur une fois."""
    consigne = consigne_incident(message)
    for _ in range(2):                                  # au plus deux essais
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)   # lit ET vérifie
        except ValidationError as err:
            premier = err.errors()[0]
            consigne += (
                f"\n\nRéponse invalide : {premier['msg']}. "
                "Corrige-la et réponds uniquement avec le JSON."
            )
    raise ValueError("Le LLM n'a pas produit de JSON valide après deux essais")
```

`python -m pytest tests/test_llm.py` : **14 passed**.

Sortie de `python -m maintai.llm "..."` pour deux messages, et le temps de réponse :

```
> python -m maintai.llm "la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin"
{"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}
(6,7 s)
> python -m maintai.llm "pompe P7 un peu chaude (62 degrés) mais tourne normalement"
{"machine": "Pompe P7", "symptome": "autre", "urgence": 2, "temperature_c": 62.0}
(6,3 s)
```

Les cinq messages, avec schéma : 3,9 s · 3,8 s · 3,7 s · 3,8 s · 3,7 s (PC
portable sans carte graphique, modèle déjà chargé). Premier appel de la
toute première mesure, modèle à charger : 97,8 s. Ce premier essai (sans
schéma) avait dépassé l'ancien délai de 120 s pendant le chargement du modèle :
le délai de `ollama()` a été porté à 300 s, puis la mesure complète a été
refaite (c'est celle reportée ici).

Un incident **valide mais faux** obtenu : le message, la réponse, et ce qui est faux.

- Message : « pompe P7 un peu chaude (62 degrés) mais tourne normalement »
- Réponse : `{"machine": "Pompe P7", "symptome": "autre", "urgence": 2, "temperature_c": 62.0}`
- Ce qui est faux : le symptôme est une chaleur, donc `surchauffe` et non `autre` ; et l'urgence devrait être 1 :
  62 °C est sous le seuil de 70 °C de la procédure de surchauffe, et le technicien dit que la pompe « tourne normalement ».
  Pydantic accepte : `autre` est dans la liste et 2 est entre 1 et 3. Pydantic vérifie la **forme**, pas la **vérité**.
- Autre cas : « urgence : le moteur du compresseur C1 est à l'arrêt, le disjoncteur a sauté » donne `symptome: "vibration"`.
  C'est valide pour Pydantic, mais faux : la machine est à l'arrêt ; le symptôme attendu serait `arret`.
- Autre cas : « la presse 3 chauffe, 85 °C, et vibre fort » donne `symptome: "vibration"`. Le formulaire n'accepte qu'un symptôme,
  et la surchauffe à 85 °C (seuil d'arrêt de la procédure) est perdue.

## 3. Sprint 2 : chercher par le sens

**Prédiction.** Avec des morceaux de 30 mots, puis de 150 mots : lequel aura le meilleur hit@3 ? le meilleur hit@1 ? Pourquoi ?

150 mots aura le meilleur hit@3 : un morceau couvre presque tout un document
court, donc la réponse attendue y est presque toujours. 30 mots aura le
meilleur hit@1 : un morceau court a un sens plus net et colle mieux à une
question précise.

**Mesuré :** 150 mots gagne le hit@3 (1,00 contre 0,93 pour 30 et 60 mots) :
la première prédiction est juste. En revanche, 30 mots n'a **pas** le meilleur
hit@1 : il est dernier (0,80), derrière 60 et 150 mots (0,87). La seconde
prédiction est fausse : à 30 mots, une idée est souvent coupée en deux et la
réponse attendue n'est plus dans le morceau trouvé.

Vos fonctions `decouper` et `chercher` :

```python
def decouper(texte: str, taille: int = 60, chevauchement: int = 15) -> list[str]:
    """Des morceaux de `taille` mots ; deux morceaux voisins partagent `chevauchement` mots."""
    if taille <= 0:
        raise ValueError("Il faut taille > 0")
    if not 0 <= chevauchement < taille:
        raise ValueError("Il faut 0 <= chevauchement < taille")
    mots = texte.split()
    pas = taille - chevauchement
    morceaux: list[str] = []
    for debut in range(0, len(mots), pas):
        morceaux.append(" ".join(mots[debut : debut + taille]))
        if debut + taille >= len(mots):  # le dernier morceau atteint la fin : aucun mot perdu
            break
    return morceaux


def chercher(question: str, index: Index, embed: Embedder, k: int = 3) -> list[dict]:
    """Les k morceaux les plus proches de la question, du plus proche au moins proche."""
    if k <= 0:
        raise ValueError("Il faut k > 0")
    vecteur_question = normaliser(embed([question]))[0]  # longueur 1
    scores = index.vecteurs @ vecteur_question           # un cosinus par morceau, d'un coup
    meilleurs = np.argsort(-scores)[:k]                  # du plus grand au plus petit
    return [
        {
            "source": index.morceaux[i]["source"],
            "texte": index.morceaux[i]["texte"],
            "score": round(float(scores[i]), 3),
        }
        for i in meilleurs
    ]
```

Sortie du script de mesure `python -m scripts.mesure_rag` (trois tailles, vraie
mesure Ollama ; le rapport détaillé est dans `reports/sprint2.json`) :

```
30 mots / chevauchement 10 : 128 morceaux, 130.2 s, hit@1=0.80 (12/15), hit@3=0.93 (14/15)
    ratée hit@3 : Le moteur de la presse est brûlant, faut-il l'arrêter ?
60 mots / chevauchement 15 :  58 morceaux,   7.7 s, hit@1=0.87 (13/15), hit@3=0.93 (14/15)
    ratée hit@3 : Le moteur de la presse est brûlant, faut-il l'arrêter ?
150 mots / chevauchement 30 :  24 morceaux,   6.6 s, hit@1=0.87 (13/15), hit@3=1.00 (15/15)
```

Construction de l'index par défaut (150 mots, chevauchement 30) et question
d'exemple, avec les commandes du TP :

```
> python -m maintai.rag.index
24 morceaux de 150 mots (chevauchement 30), vecteurs de 1024 nombres, 7 s -> ...\TP8\index

> python -m maintai.rag.index --question "Que faire si la vibration dépasse 11 mm/s ?" -k 3
0.711  procedure_vibration.md           # Procédure : vibration anormale Cette procédure s'applique à toutes l...
0.665  procedure_vibration.md           graisse. 3. Relever un spectre de vibration ; un pic à la fréquence de...
0.567  procedure_bruit_anormal.md       # Procédure : bruit anormal Un bruit anormal est le premier signe d'un...
```

Évaluations `python -m maintai.rag.evaluate` sur chaque index (en PowerShell,
`$env:MAINTAI_INDEX_DIR="index\taille_30"` avant la commande) :

```
=== taille 30 ===
hit@3 = 0.93 (14/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
hit@1 = 0.80 (12/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Tous les combien de temps graisser les roulements du moteur de la presse 3 ?
  ratée : Tous les combien d'heures faut-il vidanger le compresseur C1 ?
=== taille 60 ===
hit@3 = 0.93 (14/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
hit@1 = 0.87 (13/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Tous les combien faut-il vidanger l'huile de la presse hydraulique ?
=== taille 150 ===
hit@3 = 1.00 (15/15 questions)
hit@1 = 0.87 (13/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Tous les combien de temps graisser les roulements du moteur de la presse 3 ?
```

| Taille, chevauchement | Morceaux | Durée de l'index (s) | hit@1 | hit@3 |
|---|---|---|---|---|
| 30, 10 | 128 | 130,2 | 0,80 | 0,93 |
| 60, 15 | 58 | 7,7 | 0,87 | 0,93 |
| 150, 30 | 24 | 6,6 | 0,87 | **1,00** |

La première durée inclut le chargement du modèle d'embedding dans Ollama
(environ 2 minutes) ; les deux suivantes sont mesurées avec le modèle déjà
chargé.

Une question ratée : quel morceau la recherche a-t-elle rendu à la place, et pourquoi selon vous ?

Question : « Le moteur de la presse est brûlant, faut-il l'arrêter ? » (taille
60 mots ; c'est la seule question ratée en hit@3 pour 30 et 60 mots). Le bon
passage est dans `procedure_surchauffe.md` (« Au-delà de 85 °C : arrêt immédiat
de la machine »). Les 3 morceaux trouvés à la place :

```
0.605  rapport_incident_2024_03.md      # Rapport d'incident : presse 3, mars 2024 Le 14 mars 2024 à 9 h 40, l...
0.551  procedure_consignation.md        et isoler toutes les sources d'énergie (électrique, pneumatique, hydra...
0.547  procedure_fuite_hydraulique.md   # Procédure : fuite hydraulique Toute fuite d'huile sous pression est ...
```

Pourquoi : le rapport d'incident contient les mots de la question (« presse »,
« moteur », « arrêtée ») et la recherche les rapproche. Le mot « brûlant »
n'apparaît nulle part dans le corpus : la procédure dit « température », « °C »,
« surchauffe », et le petit modèle d'embedding (0,6 milliard de paramètres) ne
relie pas assez « brûlant » à « température excessive ». Les scores sont serrés
(0,605, 0,551, 0,547) : la recherche hésite. Avec des morceaux de 150 mots, le
passage de `procedure_surchauffe.md` devient assez long pour contenir à la fois
la mesure de température et le seuil de 85 °C : il arrive 2e (score 0,520),
donc le document est dans le top 3 et hit@3 réussit (mais hit@1 échoue encore).

## 4. Décision : l'ADR 007 « taille des morceaux »

Voir `docs/adr/007-taille-des-morceaux.md` : **150 mots, chevauchement 30**.
C'est la seule taille qui retrouve les 15 documents (hit@3 = 1,00), avec un
hit@1 égal au meilleur (0,87). Le prompt envoyé au LLM est plus long (~450 mots
au lieu de ~180), mais la question critique « le moteur est brûlant » est
justement celle que 30 et 60 mots ratent : en maintenance, mieux vaut lire un
peu plus que manquer une surchauffe. 60 mots reste le repli si la latence
devient gênante en production.

## 5. Questions de compréhension

1. **Pourquoi `extraire_incident` reçoit-elle le LLM en paramètre ? Que se passerait-il dans la CI de GitHub sinon ?**
   Pour pouvoir le remplacer : Ollama en service, un faux LLM dans les tests (qui rend des réponses choisies, valides ou non), ou un LLM par API plus tard,
   sans toucher au code. Sinon, la CI de GitHub appellerait `localhost:11434`, où il n'y a pas d'Ollama : les tests échoueraient (`ConnectError`),
   ou seraient lents et non reproductibles, car la réponse du modèle peut changer. C'est pour cela que le job `tp8` de la CI lance `pytest` sans installer Ollama.
2. **Le test `test_une_reponse_invalide_est_renvoyee_une_fois_avec_l_erreur` prouve-t-il que le vrai modèle corrige ses erreurs ?**
   Non. Il prouve que **notre code** renvoie l'erreur une seule fois puis accepte la seconde réponse. Le faux LLM rend une réponse valide
   au second essai parce qu'on l'a programmé ainsi. Rien ne dit que `qwen2.5:1.5b` corrigerait vraiment son erreur.
3. **Pourquoi faut-il le même modèle d'embedding pour l'index et pour les questions ?**
   Chaque modèle place les textes dans son propre espace de nombres. Un cosinus entre un vecteur du modèle A et un vecteur du modèle B
   ne veut rien dire, même quand les deux ont 1024 nombres. Si on change de modèle, il faut reconstruire l'index
   (c'est pour cela que `decouper` et l'index sont séparés du modèle d'embedding, passé en paramètre).
4. **Un score de 0,40 entre une question et un morceau : est-ce une bonne correspondance ?**
   Non, probablement pas. Un score ne se lit qu'en comparaison avec les autres scores du même modèle : ici les bons passages
   obtiennent environ 0,55 à 0,71, et le morceau attendu de la question ratée est à 0,52. 0,40 est sous tous nos résultats,
   au niveau du « sans rapport » indiqué dans le polycopié (environ 0,38).

## 6. Le rendu Git

Branche, commits, lien de la pull request, état de la CI (verte ?) :

Branche : `main` (push direct ; les TP8 de Yahya et Wenn sont passés par des
branches et des pull requests, mais Mazine n'a pas les droits de fusion sur le
dépôt, donc le TP8 est poussé directement sur `main`, comme les TP précédents).

Commit : `d2f6680` — « TP8 : LLM local, recherche par le sens, ADR 007 et compte
rendu » (41 fichiers, 2083 lignes ; le présent paragraphe est complété par le
commit suivant).

CI : **verte**. Le workflow `ci` du commit `d2f6680` a réussi, avec le nouveau
job `tp8` (installation, `ruff check maintai tests scripts`, `pytest` hors ligne
sans Ollama) en succès, en plus des jobs `test` et `image` du TP7 :
<https://github.com/yahyaLago/projet-deploiement-/actions/runs/49757871408>

## 7. Ce qui reste flou

- **Le premier appel au LLM est très lent sur ce PC** : 97,8 s pour charger `qwen2.5:1.5b` sur CPU, contre 3,7 s quand le modèle est déjà en mémoire.
  Il faut soit précharger le modèle, soit un délai d'attente généreux (porté à 300 s) ; en production il faudrait un serveur Ollama déjà chaud.
- **Comment choisir le seuil de score** en dessous duquel il vaut mieux répondre « je ne sais pas » plutôt que de rendre un morceau sans rapport ?
- **Comment rattraper un incident valide mais faux** (symptôme `autre` au lieu de `surchauffe`, urgence 2 au lieu de 1) : faut-il des règles métier après Pydantic,
  ou une relecture par le technicien ?
- **Comment la séance suivante donnera les 3 morceaux trouvés au LLM** sans que la réponse devienne trop lente sur un portable sans carte graphique ?

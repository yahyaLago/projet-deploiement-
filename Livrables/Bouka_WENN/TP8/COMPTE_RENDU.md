# Compte rendu · TP8, partie 1 : un LLM dans MaintAI, et la recherche par le sens

**Groupe :** G1 5IADATA Moulay Youssef  ·  **Membres :** Wenn Bouka  ·  **Date :** 10/12/2026, 10:58

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP8.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `TP/TP8`)

Sortie de `ollama list` (les deux modèles) :

```
PS C:\Users\YOGA\Desktop\lama> ollama list
NAME                    ID              SIZE      MODIFIED
qwen3-embedding:0.6b    ac6da0dfba84    639 MB    7 minutes ago
qwen2.5:1.5b            65ec06548149    986 MB    7 minutes ago
```

![ollama list](docs/captures/ollama_list.png)

Dernière ligne de `python -m pytest` avant d'écrire le moindre code :

```
16 failed, 57 passed, 4 warnings in 100.79s (0:01:40)
```

## 2. Sprint 1 : du message du technicien à un incident vérifié

**Prédiction.** Sur les 5 messages de `messages.txt`, combien de réponses du LLM seront valides **sans** le schéma imposé ? Et avec ?

Sans : 1/5 (le petit modèle encadre souvent son JSON de ```` ```json ```` et invente des symptômes hors liste)  ·  Avec : 5/5

**Mesuré :** sans schéma **0/5** (les 5 réponses sont encadrées de ```` ```json ````, et 4 sur 5 écrivent `symptom` / `urgency` en anglais) ; avec schéma **5/5**.

Votre classe `Incident` et votre fonction `extraire_incident` :

```python
class Incident(BaseModel):
    """Le formulaire que le LLM doit remplir."""

    machine: str
    symptome: Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
    urgence: int = Field(ge=1, le=3)
    temperature_c: float | None = Field(default=None, ge=-20, le=150)


def extraire_incident(message: str, llm: LLM) -> Incident:
    """Demande au LLM de remplir le formulaire ; vérifie ; renvoie l'erreur une fois ; abandonne."""
    consigne = (
        "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
        f"avec les champs machine, symptome, urgence (1 à 3), temperature_c.\n\n{message}"
    )
    for _ in range(2):                                  # au plus deux essais
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)   # lit ET vérifie
        except ValidationError as err:
            consigne += (f"\n\nRéponse invalide : {err.errors()[0]['msg']}. "
                         "Corrige-la et réponds uniquement avec le JSON.")
    raise ValueError("Le LLM n'a pas produit de JSON valide après deux essais")
```

`python -m pytest tests/test_llm.py` : 10 passed.

Sortie de `python -m maintai.llm "..."` pour deux messages, et le temps de réponse :

```
> python -m maintai.llm "la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin"
{"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}
(11,8 s)
> python -m maintai.llm "pompe P7 un peu chaude (62 degrés) mais tourne normalement"
{"machine": "Pompe P7", "symptome": "autre", "urgence": 2, "temperature_c": 62.0}
(8,2 s)
```

Les cinq messages, avec schéma : 7,7 s · 6,0 s · 8,7 s · 6,3 s · 6,9 s (portable sans carte graphique, modèle déjà chargé).
Premier appel, modèle à charger : 22,9 s.

Un incident **valide mais faux** que vous avez obtenu : le message, la réponse, et ce qui est faux.

- Message : « pompe P7 un peu chaude (62 degrés) mais tourne normalement »
- Réponse : `{"machine": "Pompe P7", "symptome": "autre", "urgence": 2, "temperature_c": 62.0}`
- Ce qui est faux : le symptôme est une chaleur, donc `surchauffe`, pas `autre` ; et l'urgence devrait être 1 : 62 °C est sous le seuil de 70 °C
  de la procédure de surchauffe, et le technicien dit que la pompe « tourne normalement ». Pydantic accepte : `autre` est dans la liste et 2 est entre 1 et 3.
  Pydantic vérifie la **forme**, pas la **vérité**.
- Autre cas : « la presse 3 chauffe, 85 °C, et vibre fort » donne `symptome: "vibration"`. Le formulaire n'accepte qu'un symptôme, et la surchauffe à 85 °C
  (seuil d'arrêt de la procédure) est perdue.

## 3. Sprint 2 : chercher par le sens

**Prédiction.** Avec des morceaux de 30 mots, puis de 150 mots : lequel aura le meilleur hit@3 ? le meilleur hit@1 ? Pourquoi ?

150 mots aura le meilleur hit@3 : un morceau couvre presque tout un document court, donc la réponse attendue y est presque toujours.
30 mots aura le meilleur hit@1 : un morceau court a un sens plus net, il colle mieux à une question précise.

**Mesuré :** 150 mots gagne les deux (hit@3 0,87 contre 0,80 ; hit@1 0,67 contre 0,53). La seconde prédiction était fausse : à 30 mots, une idée est
souvent coupée en deux et la réponse attendue n'est plus dans le morceau trouvé.

Vos fonctions `decouper` et `chercher` :

```python
def decouper(texte: str, taille: int = 60, chevauchement: int = 15) -> list[str]:
    """Des morceaux de `taille` mots ; deux morceaux voisins partagent `chevauchement` mots."""
    if not 0 <= chevauchement < taille:
        raise ValueError("Il faut 0 <= chevauchement < taille")
    mots = texte.split()
    pas = taille - chevauchement
    morceaux = []
    for debut in range(0, len(mots), pas):
        morceaux.append(" ".join(mots[debut:debut + taille]))
        if debut + taille >= len(mots):          # le dernier morceau atteint la fin : aucun mot perdu
            break
    return morceaux


def chercher(question: str, index: Index, embed: Embedder, k: int = 3) -> list[dict]:
    """Les k morceaux les plus proches de la question, du plus proche au moins proche."""
    q = normaliser(embed([question]))[0]              # le vecteur de la question, longueur 1
    scores = index.vecteurs @ q                       # un cosinus par morceau, d'un coup
    meilleurs = np.argsort(scores)[::-1][:k]          # du plus grand au plus petit
    return [
        {"source": index.morceaux[i]["source"], "texte": index.morceaux[i]["texte"],
         "score": round(float(scores[i]), 3)}
        for i in meilleurs
    ]
```

Sorties de `python -m maintai.rag.index` et `python -m maintai.rag.evaluate` (et `-k 1`) pour vos deux tailles :

```
> python -m maintai.rag.index
55 morceaux de 60 mots (chevauchement 15), vecteurs de 1024 nombres, 83 s -> ...\index
> python -m maintai.rag.index --question "Que faire si la vibration dépasse 15 mm/s ?"
0.666  procedure_vibration.md           # Procédure : vibration anormale Cette procédure s'applique à toutes l...
0.635  procedure_vibration.md           et 15 mm/s, la machine reste en service mais une inspection est progra...
0.577  procedure_vibration.md           dans le registre de maintenance. La remise en service n'est autorisée ...
> python -m maintai.rag.evaluate
hit@3 = 0.87 (13/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Tous les combien faut-il vidanger l'huile de la presse hydraulique ?
> python -m maintai.rag.evaluate -k 1
hit@1 = 0.60 (9/15 questions)

> python -m maintai.rag.index --taille 30 --chevauchement 10
118 morceaux de 30 mots (chevauchement 10), vecteurs de 1024 nombres, 94 s -> ...\index
> python -m maintai.rag.evaluate
hit@3 = 0.80 (12/15 questions)
  ratée : Tous les combien faut-il vidanger l'huile de la presse hydraulique ?
  ratée : Pourquoi la presse 3 est-elle tombée en panne en 2024 ?
  ratée : Quelle pression doit-on avoir aux prises d'air de l'atelier ?
> python -m maintai.rag.evaluate -k 1
hit@1 = 0.53 (8/15 questions)

> python -m maintai.rag.index --taille 150 --chevauchement 30
22 morceaux de 150 mots (chevauchement 30), vecteurs de 1024 nombres, 62 s -> ...\index
> python -m maintai.rag.evaluate
hit@3 = 0.87 (13/15 questions)
  ratée : Où faut-il jeter les chiffons pleins d'huile ?
  ratée : Quand a-t-on changé la courroie du compresseur C1 ?
> python -m maintai.rag.evaluate -k 1
hit@1 = 0.67 (10/15 questions)
```

| Taille, chevauchement | Morceaux | Durée de l'index (s) | hit@1 | hit@3 |
|---|---|---|---|---|
| 30, 10 | 118 | 94 | 0,53 | 0,80 |
| 60, 15 (défaut) | 55 | 83 | 0,60 | 0,87 |
| 150, 30 | 22 | 62 | 0,67 | 0,87 |

Une question ratée : quel morceau la recherche a-t-elle rendu à la place, et pourquoi selon vous ?

Question : « Le moteur de la presse est brûlant, faut-il l'arrêter ? » (60 mots). Le bon passage est dans `procedure_surchauffe.md`
(« Au-delà de 85 °C, arrêter la machine »). Les 3 morceaux trouvés :

```
0.599  rapport_incident_2024_03.md   « Rapport d'incident : presse 3 ... s'est arrêtée ... roulement du moteur ... »
0.586  notice_compresseur.md         « ... supérieure à 100 °C déclenche l'arrêt automatique ... »
0.558  notice_convoyeur.md           « ... Si le moteur ne tourne pas, vérifier d'abord l'arrêt d'urgence ... »
```

Pourquoi : le rapport d'incident contient les mots de la question (« presse », « moteur », « arrêtée ») et la recherche les rapproche.
Le mot « brûlant » n'apparaît nulle part dans le corpus : la procédure dit « température », « °C », « surchauffe », et le petit
modèle d'embedding (0,6 milliard de paramètres) ne relie pas assez « brûlant » à « température excessive ». Les scores sont serrés
(0,60, 0,59, 0,56) : la recherche hésite.

## 4. Décision : l'ADR 007 « taille des morceaux »

Voir `docs/adr/007-taille-des-morceaux.md` : **60 mots, chevauchement 15**. Même hit@3 que 150 mots (0,87), pour 2,5 fois moins de texte à
faire lire au LLM en séance 11.

## 5. Questions de compréhension

1. **Pourquoi `extraire_incident` reçoit-elle le LLM en paramètre ? Que se passerait-il dans la CI de GitHub sinon ?**
   Pour pouvoir le remplacer : Ollama en service, un faux LLM dans les tests (qui rend des réponses choisies, valides ou non), ou un LLM par API plus tard,
   sans toucher au code. Sinon, la CI de GitHub appellerait `localhost:11434`, où il n'y a pas d'Ollama : les tests échoueraient (ConnectError),
   ou seraient lents et non reproductibles, car la réponse du modèle peut changer.
2. **Le test `test_une_reponse_invalide_est_renvoyee_une_fois_avec_l_erreur` prouve-t-il que le vrai modèle corrige ses erreurs ?**
   Non. Il prouve que **notre code** renvoie l'erreur une seule fois puis accepte la seconde réponse. Le faux LLM rend une réponse valide
   au second essai parce qu'on l'a programmé ainsi. Rien ne dit que `qwen2.5:1.5b` corrigerait vraiment son erreur.
3. **Pourquoi faut-il le même modèle d'embedding pour l'index et pour les questions ?**
   Chaque modèle place les textes dans son propre espace de nombres. Un cosinus entre un vecteur du modèle A et un vecteur du modèle B
   ne veut rien dire, même quand les deux ont 1024 nombres. Si on change de modèle, il faut reconstruire l'index.
4. **Un score de 0,40 entre une question et un morceau : est-ce une bonne correspondance ?**
   Non, probablement pas. Avec ce modèle, les bons passages obtiennent environ 0,55 à 0,67, et deux phrases sans rapport environ 0,38 (polycopié).
   0,40 est au niveau du « sans rapport ». Un score ne se lit qu'en comparaison avec les autres scores du même modèle.

## 6. Le rendu Git
Branche, commits, lien de la pull request, état de la CI (verte ?) :

Branche : tp8-bouka-wenn
Commit : bc56d73 « TP8 de Wenn Bouka (LLM, recherche par le sens, ADR 007) »
Pull request : #13 tp8-bouka-wenn → main, fusionnée le 10/12/2026 (commit de fusion a1c55d6)
CI : verte, workflow ci réussi (jobs test et image en succès) : exécution

## 7. Ce qui reste flou

- Comment choisir le seuil de score en dessous duquel il vaut mieux répondre « je ne sais pas » plutôt que de rendre un morceau sans rapport.
- Comment rattraper un incident valide mais faux (symptôme « autre », mauvaise urgence) : faut-il des règles métier après Pydantic, ou une relecture par le technicien ?
- Comment la séance 11 donnera les 3 morceaux trouvés au LLM sans que la réponse devienne trop lente sur un portable sans carte graphique.

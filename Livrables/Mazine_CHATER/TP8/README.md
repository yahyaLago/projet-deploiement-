# MaintAI — TP8 : un LLM local et la recherche par le sens

Le TP8 ajoute deux briques à MaintAI, sans rien changer au modèle de panne du TP7 :

- **Sprint 1 — un LLM dans MaintAI** (`maintai/llm.py`) : un message libre d'un
  technicien est transformé en un formulaire `Incident` vérifié par Pydantic
  (`machine`, `symptome`, `urgence`, `temperature_c`). Le LLM local
  (`qwen2.5:1.5b`, servi par Ollama) remplit le formulaire ; le schéma JSON
  imposé par Ollama garantit la forme, et `extraire_incident` renvoie l'erreur
  une seule fois avant d'abandonner.
- **Sprint 2 — chercher par le sens** (`maintai/rag/`) : les 17 documents de
  `corpus/` sont découpés en morceaux, chaque morceau reçoit un vecteur du
  modèle d'embedding local (`qwen3-embedding:0.6b`), et une question retrouve
  les morceaux les plus proches par similarité cosinus. `rag_eval/` mesure
  hit@1 et hit@3 sur 15 questions de référence ; l'ADR 007 fixe la taille des
  morceaux.

Le LLM et l'embedder sont appelés par HTTP sur `http://localhost:11434`. Dans
les tests, ils sont remplacés par un faux LLM et un faux embedder : **aucun test
n'a besoin d'Ollama ni de réseau**.

## Prérequis

- Python 3.11 ou plus récent.
- [Ollama](https://ollama.com/) installé et démarré, avec les deux modèles :

```bash
ollama pull qwen2.5:1.5b
ollama pull qwen3-embedding:0.6b
```

## Installation

```bash
cd Livrables/Mazine_CHATER/TP8
python -m venv .venv
.venv\Scripts\Activate.ps1        # Linux/macOS : source .venv/bin/activate
pip install -r requirements.txt
```

## Utilisation

### Sprint 1 : message d'un technicien → incident vérifié

```bash
python -m maintai.llm "la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin"
```

Exemple de sortie obtenue :

```json
{"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}
```

Pour mesurer les 5 messages de `messages.txt` avec et sans schéma imposé :

```bash
python -m scripts.mesure_llm          # écrit reports/sprint1.json
```

« Sans schéma » ne veut pas dire sans JSON : on demande le JSON dans la
consigne mais on n'impose pas `format`. « Avec schéma » passe
`Incident.model_json_schema()` à Ollama (`ollama_incident`).

### Sprint 2 : index et recherche par le sens

```bash
# Construire l'index par défaut (150 mots, chevauchement 30) -> index/
python -m maintai.rag.index

# Poser une question à l'index existant
python -m maintai.rag.index --question "Que faire si la vibration dépasse 11 mm/s ?"

# Évaluer hit@3 puis hit@1 sur les 15 questions de rag_eval/
python -m maintai.rag.evaluate
python -m maintai.rag.evaluate -k 1

# Refaire toute la mesure des trois tailles (30/10, 60/15, 150/30)
python -m scripts.mesure_rag          # écrit reports/sprint2.json
```

Pour mesurer une autre taille que celle par défaut, on peut passer
`--taille` et `--chevauchement`, et ranger l'index dans un autre dossier avec
la variable `MAINTAI_INDEX_DIR`.

### Tests et style

```bash
pytest                                 # 40 tests, hors ligne, ~3 s
ruff check maintai tests scripts
```

La CI GitHub (`.github/workflows/ci.yml`, job `tp8`) lance exactement ces deux
commandes sans installer Ollama.

## Résultats

**Sprint 1** (5 messages, `qwen2.5:1.5b`, PC portable sans carte graphique) :

- sans schéma : **0/5** réponses valides (toutes encadrées de ```` ```json ```` et clés souvent anglaises) ;
- avec schéma : **5/5** réponses valides, 3,7 à 3,9 s par appel quand le modèle est chargé ;
- premier appel à froid (chargement du modèle) : 97,8 s.

**Sprint 2** (15 questions, `qwen3-embedding:0.6b`) :

| Taille, chevauchement | Morceaux | Index (s) | hit@1 | hit@3 |
|---|---|---|---|---|
| 30, 10 | 128 | 130,2 | 0,80 | 0,93 |
| 60, 15 | 58 | 7,7 | 0,87 | 0,93 |
| 150, 30 | 24 | 6,6 | 0,87 | **1,00** |

Le réglage retenu est **150 mots, chevauchement 30** (ADR 007) : seul réglage
qui retrouve les 15 documents, avec un hit@1 égal au meilleur. La première
durée d'index inclut le chargement du modèle ; les suivantes sont mesurées
modèle déjà chaud.

## Structure

```text
TP8/
├── maintai/
│   ├── config.py              # URL Ollama, modèles, chemins (variables d'environnement)
│   ├── llm.py                 # Incident, ollama(), extraire_incident(), CLI
│   └── rag/
│       ├── index.py           # découper, normaliser, Index, chercher, CLI
│       └── evaluate.py        # charger_questions, evaluer, CLI hit@k
├── corpus/                    # 17 documents de maintenance (.md)
├── rag_eval/questions.jsonl   # 15 questions avec leur document source attendu
├── messages.txt               # 5 messages de techniciens pour le sprint 1
├── scripts/
│   ├── mesure_llm.py          # mesure « sans schéma / avec schéma »
│   └── mesure_rag.py          # mesure hit@1 et hit@3 pour 3 tailles de morceaux
├── tests/
│   ├── test_llm.py            # 14 tests : formulaire, erreurs, Ollama simulé, CLI
│   └── test_rag.py            # 26 tests : découpage, index, cosinus, hit@k, CLI
├── docs/
│   ├── adr/007-taille-des-morceaux.md
│   └── captures/ollama_list.png
├── reports/                   # sorties JSON des mesures réelles (sprint1, sprint2)
├── CR_TP8_Mazine_CHATER.md    # compte rendu complet
├── pyproject.toml
├── pytest.ini
└── requirements.txt
```

## Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `MAINTAI_LLM_URL` | `http://localhost:11434` | adresse du serveur Ollama |
| `MAINTAI_LLM_MODEL` | `qwen2.5:1.5b` | modèle qui remplit le formulaire `Incident` |
| `MAINTAI_EMBED_MODEL` | `qwen3-embedding:0.6b` | modèle qui calcule les vecteurs |
| `MAINTAI_CORPUS_DIR` | `corpus/` | dossier des documents `.md` à indexer |
| `MAINTAI_INDEX_DIR` | `index/` | dossier où lire et écrire l'index |
| `MAINTAI_EVAL_DIR` | `rag_eval/` | dossier de `questions.jsonl` |

`get_settings()` relit l'environnement à chaque appel : les tests peuvent
changer de dossier sans redémarrer Python.

## Choix de conception

- **Le LLM est un paramètre, pas un import.** `extraire_incident(message, llm)`
  reçoit une fonction `str -> str`. En service c'est `ollama_incident` ; dans
  les tests c'est une fonction qui rend des réponses choisies.
- **Deux essais au maximum.** Si la deuxième réponse est encore invalide,
  `extraire_incident` lève `ValueError`. Pydantic vérifie la forme, pas la
  vérité : un incident valide peut rester faux (voir le compte rendu).
- **Même modèle d'embedding pour l'index et pour les questions.** Changer de
  modèle oblige à reconstruire l'index.
- **Index sur disque.** `vecteurs.npy` (une ligne par morceau) et
  `morceaux.jsonl` sont écrits une fois ; une question ne calcule qu'un seul
  vecteur, puis un produit matriciel donne tous les cosinus.
- **Taille des morceaux : 150 mots, chevauchement 30** (ADR 007).

## Ce qui reste à faire

Voir la section « Ce qui reste flou » du compte rendu : seuil de rejet quand
aucun morceau n'est pertinent, validation métier après Pydantic, et branchement
des morceaux retrouvés dans un LLM (séance suivante).

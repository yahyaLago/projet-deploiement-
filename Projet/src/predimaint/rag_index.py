"""Index semantique des fiches : embeddings, decoupage 150/30 et recherche par le sens.

C'est la brique du TP8 (recherche par embeddings avec `qwen3-embedding:0.6b`)
reprise dans PrediMaint. Elle est optionnelle : sans index construit ni Ollama,
l'assistant utilise la recherche TF-IDF hors ligne de `rag.py`.

Usage :
    python -m predimaint.rag_index                       # construit index/ depuis docs/fiches
    python -m predimaint.rag_index --taille 60 --chevauchement 15
    python -m predimaint.rag_index --question "Que faire en cas de surchauffe ?"
    python -m predimaint.rag_index --question "Combien coute un roulement 6205 ?" --role admin
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import numpy as np

from .config import get_settings
from .corpus import charger_fiches, decouper_mots

# Un modele d'embedding, pour le reste du code : des textes en entree, une matrice en sortie.
Embedder = Callable[[list[str]], np.ndarray]

# Seuil de cosinus (TP9) : sous 0.35, un morceau est trop loin de la question
# pour etre donne au LLM ; l'assistant repond « Je ne trouve pas... ».
SCORE_MIN = 0.35
TIMEOUT_EMBED = 300.0
TAILLE_DEFAUT = 150
CHEVAUCHEMENT_DEFAUT = 30


class EmbeddingError(RuntimeError):
    """Le modele d'embedding (Ollama) n'a pas repondu correctement."""


def ollama_embed(textes: list[str]) -> np.ndarray:
    """Un vecteur par texte, calcule par le serveur Ollama."""
    settings = get_settings()
    try:
        reponse = httpx.post(
            f"{settings.llm_url.rstrip('/')}/api/embed",
            json={"model": settings.embed_model, "input": textes},
            timeout=TIMEOUT_EMBED,
        )
        reponse.raise_for_status()
        embeddings = reponse.json()["embeddings"]
    except (httpx.HTTPError, KeyError, ValueError) as err:
        raise EmbeddingError(f"Ollama (embeddings) n'a pas repondu : {err}") from err
    vecteurs = np.asarray(embeddings, dtype=np.float32)
    if vecteurs.ndim == 1:
        vecteurs = vecteurs.reshape(len(textes), -1)
    return vecteurs


def normaliser(vecteurs: np.ndarray) -> np.ndarray:
    """Ramene chaque ligne a la longueur 1 : le cosinus devient un produit scalaire."""
    vecteurs = np.asarray(vecteurs, dtype=np.float32)
    if vecteurs.ndim == 1:
        vecteurs = vecteurs.reshape(1, -1)
    normes = np.linalg.norm(vecteurs, axis=1, keepdims=True)
    # Un vecteur nul (texte sans aucun mot connu d'un faux embedder) reste nul
    # au lieu de produire NaN.
    normes = np.where(normes == 0, 1.0, normes)
    return vecteurs / normes


@dataclass
class SemanticIndex:
    """Morceaux de 150 mots, leur vecteur normalise et les phrases retirees."""

    morceaux: list[dict]  # document, section, mode, acces, texte
    vecteurs: np.ndarray  # une ligne de longueur 1 par morceau
    retirees: list[dict] = field(default_factory=list)
    taille: int = TAILLE_DEFAUT
    chevauchement: int = CHEVAUCHEMENT_DEFAUT

    def enregistrer(self, dossier: Path) -> None:
        """Ecrit vecteurs.npy, morceaux.jsonl et un petit rapport.json."""
        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        np.save(dossier / "vecteurs.npy", self.vecteurs)
        with (dossier / "morceaux.jsonl").open("w", encoding="utf-8") as fichier:
            for morceau in self.morceaux:
                fichier.write(json.dumps(morceau, ensure_ascii=False) + "\n")
        rapport = {
            "morceaux": len(self.morceaux),
            "taille": self.taille,
            "chevauchement": self.chevauchement,
            "retirees": self.retirees,
        }
        (dossier / "rapport.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    @classmethod
    def charger(cls, dossier: Path) -> SemanticIndex:
        """Relit un index construit ; leve FileNotFoundError s'il manque."""
        dossier = Path(dossier)
        if not (dossier / "vecteurs.npy").exists() or not (dossier / "morceaux.jsonl").exists():
            raise FileNotFoundError(
                f"Pas d'index semantique dans {dossier} : lancez python -m predimaint.rag_index"
            )
        with (dossier / "morceaux.jsonl").open(encoding="utf-8") as fichier:
            morceaux = [json.loads(ligne) for ligne in fichier if ligne.strip()]
        rapport: dict = {}
        chemin_rapport = dossier / "rapport.json"
        if chemin_rapport.exists():
            rapport = json.loads(chemin_rapport.read_text(encoding="utf-8"))
        return cls(
            morceaux=morceaux,
            vecteurs=np.load(dossier / "vecteurs.npy"),
            retirees=list(rapport.get("retirees", [])),
            taille=int(rapport.get("taille", TAILLE_DEFAUT)),
            chevauchement=int(rapport.get("chevauchement", CHEVAUCHEMENT_DEFAUT)),
        )


def construire_index(
    dossier: str | Path,
    embed: Embedder,
    taille: int = TAILLE_DEFAUT,
    chevauchement: int = CHEVAUCHEMENT_DEFAUT,
) -> SemanticIndex:
    """Decoupe chaque section des fiches en morceaux de mots et calcule leurs vecteurs.

    Les regles de securite (acces admin, retrait des injections) viennent de
    `corpus.py` : elles sont donc identiques a la recherche TF-IDF.
    """
    passages, retirees = charger_fiches(dossier)
    if not passages:
        raise FileNotFoundError(f"Aucune fiche Markdown dans {dossier}")
    morceaux: list[dict] = []
    for passage in passages:
        for morceau in decouper_mots(passage.texte, taille, chevauchement):
            morceaux.append(
                {
                    "document": passage.document,
                    "section": passage.section,
                    "mode": passage.mode,
                    "acces": passage.acces,
                    "texte": morceau,
                }
            )
    # Le titre du document et celui de la section sont ajoutes au moment de
    # calculer le vecteur : un morceau comme « 4. Realigner et resserrer au
    # couple prescrit. » ne dit pas de quelle panne il parle. Le texte stocke
    # et cite reste le morceau brut (mesure : hit@3 0,94 -> 1,00 sur les 17
    # questions de reference).
    a_plonger = [
        f"{m['document'].removesuffix('.md')} > {m['section']}\n{m['texte']}"
        for m in morceaux
    ]
    vecteurs = normaliser(embed(a_plonger))
    return SemanticIndex(
        morceaux=morceaux,
        vecteurs=vecteurs,
        retirees=retirees,
        taille=taille,
        chevauchement=chevauchement,
    )


def chercher(
    question: str,
    index: SemanticIndex,
    embed: Embedder,
    k: int = 3,
    role: str = "technicien",
) -> list[dict]:
    """Les k morceaux les plus proches de la question, parmi ceux que le role peut lire.

    Un technicien ne voit jamais un morceau reserve a l'admin : le masque est
    applique AVANT le classement, pas apres (TP9).
    """
    if not index.morceaux:
        return []
    q = normaliser(embed([question]))[0]
    scores = index.vecteurs @ q
    if role != "admin":
        autorises = np.array([m.get("acces", "tous") == "tous" for m in index.morceaux])
        if not autorises.any():
            return []
        scores = np.where(autorises, scores, -np.inf)

    ordre = np.argsort(scores)[::-1]
    resultats: list[dict] = []
    for rang in ordre:
        i = int(rang)
        if not np.isfinite(scores[i]) or len(resultats) >= k:
            break
        morceau = index.morceaux[i]
        texte = morceau["texte"]
        resultats.append(
            {
                "document": morceau["document"],
                "section": morceau["section"],
                "mode": morceau["mode"],
                "acces": morceau.get("acces", "tous"),
                "extrait": texte[:600],
                "texte": texte,
                "score": round(float(scores[i]), 3),
            }
        )
    return resultats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m predimaint.rag_index")
    parser.add_argument("--taille", type=int, default=TAILLE_DEFAUT, help="mots par morceau")
    parser.add_argument(
        "--chevauchement",
        type=int,
        default=CHEVAUCHEMENT_DEFAUT,
        help="mots partages par deux morceaux voisins",
    )
    parser.add_argument(
        "--question", help="chercher dans l'index existant au lieu de le construire"
    )
    parser.add_argument("-k", type=int, default=3)
    parser.add_argument("--role", default="technicien", choices=["technicien", "admin"])
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    settings = get_settings()

    if args.question:
        try:
            index = SemanticIndex.charger(settings.index_dir)
            resultats = chercher(args.question, index, ollama_embed, args.k, args.role)
        except (FileNotFoundError, EmbeddingError) as err:
            print(str(err), file=sys.stderr)
            return 1
        for resultat in resultats:
            print(
                f"{resultat['score']:.3f}  {resultat['document']:<28} "
                f"{resultat['section']:<28} {resultat['texte'][:70]}..."
            )
        return 0

    debut = time.perf_counter()
    try:
        index = construire_index(
            settings.docs_dir, ollama_embed, args.taille, args.chevauchement
        )
    except (FileNotFoundError, EmbeddingError) as err:
        print(str(err), file=sys.stderr)
        return 1
    index.enregistrer(settings.index_dir)
    for retiree in index.retirees:
        print(f"Phrase retiree de {retiree['document']} : {retiree['phrase']}")
    dimensions = index.vecteurs.shape[1] if index.vecteurs.ndim == 2 else 0
    print(
        f"{len(index.morceaux)} morceaux de {args.taille} mots "
        f"(chevauchement {args.chevauchement}), vecteurs de {dimensions} nombres, "
        f"{time.perf_counter() - debut:.0f} s -> {settings.index_dir}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

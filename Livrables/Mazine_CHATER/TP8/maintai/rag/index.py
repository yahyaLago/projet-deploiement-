"""L'index des documents : découper, calculer les vecteurs une fois, chercher par le sens.

Usage :
    python -m maintai.rag.index                         (construit l'index de corpus/)
    python -m maintai.rag.index --taille 150 --chevauchement 30
    python -m maintai.rag.index --question "Que faire si la vibration dépasse 11 mm/s ?"
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
import numpy as np

from maintai.config import get_settings

# Un modèle d'embedding, pour le reste du code : des textes en entrée, une matrice en sortie.
Embedder = Callable[[list[str]], np.ndarray]


def ollama_embed(textes: list[str]) -> np.ndarray:
    """Un vecteur par texte, calculé par le serveur Ollama (une ligne par texte)."""
    settings = get_settings()
    reponse = httpx.post(
        f"{settings.llm_url}/api/embed",
        json={"model": settings.embed_model, "input": textes},
        timeout=600,
    )
    reponse.raise_for_status()
    return np.array(reponse.json()["embeddings"], dtype=np.float32)


def normaliser(vecteurs: np.ndarray) -> np.ndarray:
    """Ramène chaque ligne à la longueur 1 : le cosinus devient un simple produit scalaire."""
    normes = np.linalg.norm(vecteurs, axis=1, keepdims=True)
    # Une ligne nulle (vecteur absent) reste nulle au lieu de produire des NaN.
    normes_sures = np.where(normes == 0, 1.0, normes)
    return vecteurs / normes_sures


def decouper(texte: str, taille: int = 150, chevauchement: int = 30) -> list[str]:
    """Des morceaux de `taille` mots ; deux morceaux voisins partagent `chevauchement` mots.

    Le pas vaut `taille - chevauchement`. On s'arrête dès que le dernier morceau
    atteint la fin du texte : aucun mot n'est perdu et aucun morceau inutile
    n'est ajouté.
    """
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


@dataclass
class Index:
    """Morceaux de texte et leurs vecteurs normalisés (une ligne par morceau)."""

    morceaux: list[dict]  # {"source": "procedure_vibration.md", "texte": "..."}
    vecteurs: np.ndarray

    def enregistrer(self, dossier: Path) -> None:
        """Écrit l'index sur disque : vecteurs NumPy + morceaux JSON Lines."""
        dossier.mkdir(parents=True, exist_ok=True)
        np.save(dossier / "vecteurs.npy", self.vecteurs)
        with (dossier / "morceaux.jsonl").open("w", encoding="utf-8") as fichier:
            for morceau in self.morceaux:
                fichier.write(json.dumps(morceau, ensure_ascii=False) + "\n")

    @classmethod
    def charger(cls, dossier: Path) -> Index:
        """Relit un index enregistré ; message clair s'il n'existe pas encore."""
        if not (dossier / "vecteurs.npy").exists():
            raise FileNotFoundError(
                f"Pas d'index dans {dossier} : lancez python -m maintai.rag.index"
            )
        with (dossier / "morceaux.jsonl").open(encoding="utf-8") as fichier:
            morceaux = [json.loads(ligne) for ligne in fichier if ligne.strip()]
        vecteurs = np.load(dossier / "vecteurs.npy")
        if len(morceaux) != len(vecteurs):
            raise ValueError(
                f"Index incohérent dans {dossier} : {len(morceaux)} morceaux "
                f"pour {len(vecteurs)} vecteurs"
            )
        return cls(morceaux, vecteurs)


def construire_index(
    dossier: Path, embed: Embedder, taille: int = 150, chevauchement: int = 30
) -> Index:
    """Découpe chaque document .md du dossier et calcule le vecteur de chaque morceau."""
    morceaux = [
        {"source": chemin.name, "texte": morceau}
        for chemin in sorted(dossier.glob("*.md"))
        for morceau in decouper(chemin.read_text(encoding="utf-8"), taille, chevauchement)
    ]
    if not morceaux:
        raise FileNotFoundError(f"Aucun document .md dans {dossier}")
    vecteurs = normaliser(embed([morceau["texte"] for morceau in morceaux]))
    return Index(morceaux, vecteurs)


def chercher(question: str, index: Index, embed: Embedder, k: int = 3) -> list[dict]:
    """Les k morceaux les plus proches de la question, du plus proche au moins proche."""
    if k <= 0:
        raise ValueError("Il faut k > 0")
    vecteur_question = normaliser(embed([question]))[0]  # longueur 1
    scores = index.vecteurs @ vecteur_question  # un cosinus par morceau, d'un coup
    meilleurs = np.argsort(-scores)[:k]  # du plus grand au plus petit
    return [
        {
            "source": index.morceaux[i]["source"],
            "texte": index.morceaux[i]["texte"],
            "score": round(float(scores[i]), 3),
        }
        for i in meilleurs
    ]


def main(argv: list[str] | None = None) -> int:
    """Construit l'index, ou interroge l'index existant avec --question."""
    parser = argparse.ArgumentParser(prog="python -m maintai.rag.index")
    parser.add_argument("--taille", type=int, default=150, help="mots par morceau")
    parser.add_argument(
        "--chevauchement", type=int, default=30, help="mots partagés par deux morceaux voisins"
    )
    parser.add_argument("--question", help="chercher dans l'index existant au lieu de le construire")
    parser.add_argument("-k", type=int, default=3)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    settings = get_settings()

    if args.question:
        index = Index.charger(settings.index_dir)
        for resultat in chercher(args.question, index, ollama_embed, args.k):
            extrait = resultat["texte"][:70]
            print(f"{resultat['score']:.3f}  {resultat['source']:<32} {extrait}...")
        return 0

    debut = time.perf_counter()
    index = construire_index(settings.corpus_dir, ollama_embed, args.taille, args.chevauchement)
    index.enregistrer(settings.index_dir)
    duree = time.perf_counter() - debut
    print(
        f"{len(index.morceaux)} morceaux de {args.taille} mots "
        f"(chevauchement {args.chevauchement}), "
        f"vecteurs de {index.vecteurs.shape[1]} nombres, {duree:.0f} s -> {settings.index_dir}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

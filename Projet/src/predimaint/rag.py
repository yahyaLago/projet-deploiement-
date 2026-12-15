"""Assistant documentaire (RAG par recherche, sans LLM).

Le principe reste celui d'un RAG : on découpe les fiches de maintenance en
passages, on indexe ces passages, on retrouve les plus proches d'une question
et on répond **avec la source**. La différence assumée avec un RAG génératif :
la réponse est le passage retrouvé, pas un texte réécrit par un modèle de
langage. C'est volontaire pour cette phase :

- aucun appel réseau, aucune donnée envoyée à un tiers (question de
  confidentialité du cahier des charges) ;
- aucune hallucination possible : la réponse est un extrait sourcé ;
- testable hors ligne, sans clé d'API.

Un vrai générateur pourra être branché plus tard sur `search()`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Mots vides français : ils n'aident pas à distinguer les fiches.
STOPWORDS = [
    "le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en",
    "dans", "pour", "par", "sur", "avec", "sans", "au", "aux", "ce", "cette",
    "ces", "il", "elle", "on", "nous", "vous", "ils", "elles", "que", "qui",
    "quoi", "comment", "pourquoi", "quand", "quel", "quelle", "quels",
    "quelles", "est", "sont", "a", "ai", "as", "ont", "faire", "faut", "peut",
    "plus", "moins", "tres", "son", "sa", "ses", "leur", "leurs", "d", "l",
    "s", "n", "j", "c", "y", "ne", "pas", "se", "si",
]

MOTIF_TITRE = re.compile(r"^#{1,2}\s+")
# Un code de mode cite dans la question (« HDF », « que faire en cas de TWF ? »)
# restreint la recherche a la fiche correspondante.
MOTIF_MODE = re.compile(r"\b(twf|hdf|pwf|osf|rnf)\b", re.IGNORECASE)


def _sans_accents(texte: str) -> str:
    """Normalise pour que « température » et « temperature » se rencontrent."""
    decompose = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def _decouper(chemin: Path) -> list[Passage]:
    """Decoupe une fiche Markdown en un passage par titre de niveau 1 ou 2."""
    mode = chemin.stem.split("-")[0].upper()
    section = "Présentation"
    est_titre = False
    tampon: list[str] = []
    passages: list[Passage] = []

    def vider(section_courante: str, titre: bool) -> None:
        texte = " ".join(tampon).strip()
        if texte:
            passages.append(
                Passage(
                    document=chemin.name,
                    section=section_courante,
                    mode=mode,
                    texte=texte,
                    titre=titre,
                )
            )
        tampon.clear()

    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if MOTIF_TITRE.match(ligne):
            vider(section, est_titre)
            # Un titre de niveau 1 (#) ouvre le bloc d'en-tete de la fiche
            # (mode, code, famille) ; les titres de niveau 2 (##) ouvrent une
            # vraie section de contenu.
            est_titre = ligne.startswith("# ")
            section = ligne.lstrip("# ").strip()
        elif ligne.strip():
            tampon.append(ligne.strip())
    vider(section, est_titre)
    return passages


@dataclass(frozen=True)
class Passage:
    """Un morceau de fiche, indexable et citable."""

    document: str
    section: str
    mode: str
    texte: str
    titre: bool = False


class Assistant:
    """Index TF-IDF des fiches de maintenance."""

    def __init__(self, dossier: str | Path) -> None:
        self.dossier = Path(dossier)
        self.passages = self._charger()
        if not self.passages:
            raise FileNotFoundError(f"Aucune fiche Markdown dans {self.dossier}")

        self.vectoriseur = TfidfVectorizer(
            preprocessor=_sans_accents,
            ngram_range=(1, 2),
            sublinear_tf=True,
            stop_words=STOPWORDS,
            token_pattern=r"(?u)\b\w\w+\b",
        )
        self.matrice = self.vectoriseur.fit_transform(
            [f"{p.section} {p.texte}" for p in self.passages]
        )

    def _charger(self) -> list[Passage]:
        passages: list[Passage] = []
        for chemin in sorted(self.dossier.glob("*.md")):
            passages.extend(_decouper(chemin))
        return passages

    def search(
        self, question: str, mode: str | None = None, k: int = 3
    ) -> list[dict]:
        """Renvoie les passages les plus proches, avec source et score."""
        requete = self.vectoriseur.transform([question])
        scores = cosine_similarity(requete, self.matrice).ravel()

        if not mode:
            cite = MOTIF_MODE.search(_sans_accents(question))
            if cite:
                mode = cite.group(1).upper()

        candidats = list(range(len(self.passages)))
        if mode:
            filtres = [i for i in candidats if self.passages[i].mode == mode.upper()]
            if filtres:  # si le mode existe, on ne cherche que dedans
                candidats = filtres

        candidats.sort(key=lambda i: scores[i], reverse=True)

        # Le bloc d'en-tete de chaque fiche (mode, code, famille) est indexe
        # pour qu'une question du type « HDF » trouve la bonne fiche, mais on
        # prefere citer une section de contenu (symptomes, procedure) des
        # qu'une telle section repond a la question.
        contenu = [i for i in candidats if not self.passages[i].titre and scores[i] > 0]
        if contenu:
            candidats = contenu

        resultats = []
        for i in candidats[:k]:
            if scores[i] <= 0:
                continue
            passage = self.passages[i]
            resultats.append(
                {
                    "document": passage.document,
                    "section": passage.section,
                    "mode": passage.mode,
                    "extrait": passage.texte[:600],
                    "score": round(float(scores[i]), 3),
                }
            )
        return resultats

    def answer(self, question: str, mode: str | None = None) -> dict:
        """Réponse sourcée : le meilleur passage, plus la liste des sources."""
        sources = self.search(question, mode=mode, k=3)
        if not sources:
            return {
                "answer": (
                    "Aucune fiche ne correspond à cette question. "
                    "Reformulez avec un symptôme (usure, température, puissance, "
                    "surcharge) ou choisissez un mode de panne."
                ),
                "sources": [],
                "mode": mode,
            }

        meilleur = sources[0]
        answer = (
            f"[{meilleur['mode']} · {meilleur['section']}] "
            f"{meilleur['extrait']}\n\n"
            f"Source : {meilleur['document']} > {meilleur['section']}"
        )
        return {"answer": answer, "sources": sources, "mode": mode}

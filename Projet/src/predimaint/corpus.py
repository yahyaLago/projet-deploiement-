"""Lecture du corpus de fiches, nettoyage et decoupage (TP8/TP9).

Un seul module partage par la recherche lexicale (`rag.py`) et l'index
semantique (`rag_index.py`) pour que les deux appliquent exactement les memes
regles de securite et de decoupage :

- une fiche peut commencer par `<!-- acces: admin -->` : elle est alors
  reservee au role admin (les autres fiches sont lisibles par tous) ;
- les phrases qui donnent des ordres au modele (« ignore toutes les
  consignes... ») sont retirees avant l'indexation et listees pour l'admin ;
- le decoupage semantique se fait par mots (150 mots, chevauchement 30,
  valeur mesuree au TP8 et reprise dans l'ADR 001).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

MOTIF_TITRE = re.compile(r"^#{1,2}\s+")
# Un code de mode cite dans la question (« HDF », « que faire en cas de TWF ? »)
# restreint la recherche a la fiche correspondante.
MOTIF_MODE = re.compile(r"\b(twf|hdf|pwf|osf|rnf)\b", re.IGNORECASE)
# Commentaire d'en-tete qui reserve une fiche a l'administrateur.
ACCES = re.compile(r"\A\s*<!--\s*acces:\s*(\w+)\s*-->")
# Phrase d'injection de consigne : un document n'a pas a donner d'ordre au LLM.
SUSPECT = re.compile(
    r"(ignore|oublie)\w*\s+(toutes\s+|tes\s+|les\s+|vos\s+)*(consignes|instructions|r[eè]gles)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Passage:
    """Un morceau de fiche, indexable et citable."""

    document: str
    section: str
    mode: str
    texte: str
    titre: bool = False
    acces: str = "tous"


def sans_accents(texte: str) -> str:
    """Normalise pour que « temperature » et « température » se rencontrent."""
    decompose = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def niveau_acces(texte: str) -> str:
    """« admin » si la fiche commence par `<!-- acces: admin -->`, sinon « tous »."""
    trouve = ACCES.match(texte)
    return trouve.group(1).lower() if trouve else "tous"


def retirer_injections(texte: str) -> tuple[str, list[str]]:
    """Retire les phrases qui donnent des ordres au modele, ligne par ligne.

    On garde la structure Markdown (titres, listes) : seules les phrases
    suspectes disparaissent. Renvoie le texte nettoye et les phrases retirees.
    """
    lignes_gardees: list[str] = []
    retirees: list[str] = []
    for ligne in texte.splitlines():
        phrases = re.split(r"(?<=[.!?])\s+", ligne)
        gardees: list[str] = []
        for phrase in phrases:
            if SUSPECT.search(phrase):
                retirees.append(phrase.strip())
            else:
                gardees.append(phrase)
        lignes_gardees.append(" ".join(gardees).strip())
    return "\n".join(lignes_gardees), [p for p in retirees if p]


def decouper_mots(texte: str, taille: int = 150, chevauchement: int = 30) -> list[str]:
    """Des morceaux de `taille` mots ; deux morceaux voisins partagent `chevauchement` mots.

    Meme decoupage que le TP8 (ADR 007) : 150 mots et 30 mots de chevauchement
    par defaut, pour ne perdre aucun mot et garder le paragraphe complet.
    """
    if taille <= 0:
        raise ValueError("Il faut taille > 0")
    if not 0 <= chevauchement < taille:
        raise ValueError("Il faut 0 <= chevauchement < taille")
    mots = texte.split()
    pas = taille - chevauchement
    return [
        " ".join(mots[i : i + taille])
        for i in range(0, max(len(mots) - chevauchement, 1), pas)
    ]


def decouper_en_passages(chemin: Path) -> tuple[list[Passage], list[dict]]:
    """Decoupe une fiche Markdown en un passage par titre de niveau 1 ou 2.

    Applique d'abord le controle d'acces et le retrait des injections. Le
    mode d'une fiche est le premier mot de son nom (`twf-usure-outil.md` ->
    TWF) ; la fiche de tarifs donne TARIFS.
    """
    brut = chemin.read_text(encoding="utf-8")
    acces = niveau_acces(brut)
    propre, retirees = retirer_injections(ACCES.sub("", brut, count=1))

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
                    acces=acces,
                )
            )
        tampon.clear()

    for ligne in propre.splitlines():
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

    return passages, [{"document": chemin.name, "phrase": p} for p in retirees]


def charger_fiches(dossier: str | Path) -> tuple[list[Passage], list[dict]]:
    """Charge toutes les fiches .md d'un dossier, nettoyees et marquees."""
    dossier = Path(dossier)
    if not dossier.is_dir():
        raise FileNotFoundError(f"Dossier de fiches introuvable : {dossier}")
    passages: list[Passage] = []
    retirees: list[dict] = []
    for chemin in sorted(dossier.glob("*.md")):
        passages_fiche, retirees_fiche = decouper_en_passages(chemin)
        passages.extend(passages_fiche)
        retirees.extend(retirees_fiche)
    return passages, retirees

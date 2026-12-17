"""Fonctions des exercices du TP8 : nettoyage des réponses et recherche par les mots."""
import re

MOT = re.compile(r"[a-zà-ÿ]+")


def nettoyer(brut: str) -> str:
    """Retire les balises Markdown ```json ... ``` qui entourent parfois la réponse du modèle."""
    texte = brut.strip()
    if texte.startswith("```"):
        lignes = texte.splitlines()
        if lignes and lignes[0].startswith("```"):
            lignes = lignes[1:]                 # la ligne ```json (ou ```)
        if lignes and lignes[-1].strip() == "```":
            lignes = lignes[:-1]                # la fermeture ```
        texte = "\n".join(lignes).strip()
    return texte


def mots_clefs(texte: str) -> set[str]:
    """Les mots de plus de 3 lettres, en minuscules (les chiffres et la ponctuation sont ignorés)."""
    return {mot for mot in MOT.findall(texte.lower()) if len(mot) > 3}


def chercher_mots(question: str, morceaux: list[dict], k: int = 3) -> list[dict]:
    """Les k morceaux qui partagent le plus de mots de plus de 3 lettres avec la question.

    Aucun embedding : le score est simplement le nombre de mots communs.
    En cas d'égalité, l'ordre du corpus est conservé.
    """
    mots_question = mots_clefs(question)
    scores = [(len(mots_question & mots_clefs(m["texte"])), i, m) for i, m in enumerate(morceaux)]
    scores.sort(key=lambda t: (-t[0], t[1]))
    return [{**m, "score": score} for score, _, m in scores[:k]]

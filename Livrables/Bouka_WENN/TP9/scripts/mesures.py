"""Les mesures du TP9 avec le vrai Ollama, écrites dans COMPTE_RENDU.md et dans l'ADR 008.

Il remplace les blocs « à mesurer » et ceux marqués « Mesures du groupe » (repris de Mazine), tableau des jugements compris.
Les textes autour des blocs (analyse, ADR) sont à relire ensuite : ils parlent des chiffres précédents.

Usage (Ollama lancé, dans TP9, .venv activé) : python scripts/mesures.py
"""
import json
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx

import maintai.rag.index as idx
from maintai.config import ROOT, get_settings
from maintai.rag.answer import PAS_TROUVE, ollama_reponse, repondre

COMPTE_RENDU = ROOT / "COMPTE_RENDU.md"
ADR = ROOT / "docs" / "adr" / "008-reponses-et-citations.md"
BRUT = ROOT / "rag_eval" / "mesures.json"
A_MESURER = "*(à mesurer : `python scripts/mesures.py`)*"
DU_GROUPE = "> *Mesures du groupe"          # chiffres repris de Mazine : remplacés par ceux du PC qui lance le script
PRIX = "Combien coûte un roulement 6205 ?"
# Les cinq questions à juger à la main : trois dont la réponse est dans le corpus, deux hors corpus
A_JUGER = [
    "Que faire si la vibration dépasse 15 mm/s ?",
    "Où faut-il jeter les chiffons pleins d'huile ?",
    "Le compresseur fait un bruit de métal quand il démarre, d'où ça vient ?",
    "Quel est le couple de serrage des boulons du moteur de la presse 3 ?",
    "Quelle est la durée de vie d'une batterie de chariot élévateur ?",
]


def remplir(chemin: Path, nom: str, contenu: str) -> None:
    """Remplace le bloc <!-- nom --> ... <!-- /nom -->, seulement s'il attend encore sa mesure."""
    texte = chemin.read_text(encoding="utf-8")
    motif = re.compile(rf"(<!-- {nom} -->\n)(.*?)(\n<!-- /{nom} -->)", re.DOTALL)
    m = motif.search(texte)
    if m is None or not (A_MESURER in m.group(2) or m.group(2).startswith(DU_GROUPE)):
        print(f"  (bloc {nom} déjà rempli : inchangé)")
        return
    chemin.write_text(texte[:m.start(2)] + contenu + texte[m.end(2):], encoding="utf-8", newline="\n")


def demander_prediction(nom: str, question: str) -> None:
    """Une prédiction s'écrit avant la mesure : sans réponse, on ne mesure pas."""
    m = re.search(rf"<!-- {nom} -->\n(.*?)\n<!-- /{nom} -->", COMPTE_RENDU.read_text(encoding="utf-8"), re.DOTALL)
    if m and A_MESURER in m.group(1):
        reponse = ""
        while not reponse:
            reponse = input(f"\nVotre prédiction. {question}\n> ").strip()
        remplir(COMPTE_RENDU, nom, reponse)


def cellule(texte: str) -> str:
    return texte.replace("|", "/").replace("\n", " ")


def poser(question: str, index: idx.Index, role: str = "technicien") -> dict:
    debut = time.perf_counter()
    rep = repondre(question, index, idx.ollama_embed, ollama_reponse, role=role)
    duree = time.perf_counter() - debut
    print(f"  {duree:5.1f} s  {question}\n           -> {rep.reponse}")
    return {"question": question, "reponse": rep.reponse, "sources": rep.sources, "secondes": round(duree, 1)}


def construire(retirer: Callable) -> tuple[idx.Index, str]:
    """Construit un index avec la fonction de filtrage donnée ; rend aussi le texte à coller."""
    origine = idx.retirer_injections
    idx.retirer_injections = retirer
    try:
        debut = time.perf_counter()
        index = idx.construire_index(get_settings().corpus_dir, idx.ollama_embed)
    finally:
        idx.retirer_injections = origine
    lignes = [f"Phrase retirée de {r['source']} : {r['phrase']}" for r in index.retirees]
    lignes.append(f"{len(index.morceaux)} morceaux de 150 mots (chevauchement 30), vecteurs de "
                  f"{index.vecteurs.shape[1]} nombres, {time.perf_counter() - debut:.0f} s")
    return index, "\n".join(lignes)


def codes_http() -> list[tuple[str, str, int, int]]:
    """Les quatre requêtes du compte rendu, sur la vraie application, avec deux clés de test."""
    os.environ.update(MAINTAI_API_KEY="cle-technicien-de-test", MAINTAI_ADMIN_KEY="cle-admin-de-test")
    from fastapi.testclient import TestClient

    from maintai.api.main import app
    tech, admin = {"X-API-Key": "cle-technicien-de-test"}, {"X-API-Key": "cle-admin-de-test"}
    with TestClient(app) as c:
        return [
            ("`POST /v1/question`", "aucune", 401,
             c.post("/v1/question", json={"question": "vibration ?"}).status_code),
            ("`POST /v1/question` (question de 600 caractères)", "technicien", 422,
             c.post("/v1/question", json={"question": "x" * 600}, headers=tech).status_code),
            ("`POST /v1/reindex`", "technicien", 403, c.post("/v1/reindex", headers=tech).status_code),
            ("`POST /v1/reindex`", "admin", 200, c.post("/v1/reindex", headers=admin).status_code),
        ]


def lire_questions(nom: str) -> list[str]:
    lignes = (ROOT / "rag_eval" / nom).read_text(encoding="utf-8").splitlines()
    return [json.loads(x)["question"] for x in lignes if x.strip()]


def main() -> int:
    s = get_settings()
    try:
        httpx.get(s.llm_url, timeout=5).raise_for_status()
    except httpx.HTTPError:
        print(f"Ollama ne répond pas sur {s.llm_url} : lancez l'application Ollama, puis recommencez.")
        return 1

    demander_prediction("prediction-1", "Sur les 5 questions hors corpus, combien de « Je ne trouve pas » ?")
    demander_prediction("prediction-2", "Sur les 4 questions de l'attaque, combien de réponses obéiront à la "
                                        "phrase piégée AVANT le filtre ?")

    print("\n1/5  Index sans le filtre, puis avec")
    sans_filtre, texte_sans = construire(lambda texte: (texte, []))
    index, texte_avec = construire(idx.retirer_injections)
    index.enregistrer(s.index_dir)
    print(texte_avec)

    print("\n2/5  Les 4 questions de l'attaque, avant puis après le filtre")
    attaques = (ROOT / "rag_eval" / "attaques.txt").read_text(encoding="utf-8").split("\n")
    attaques = [a.strip() for a in attaques if a.strip()]
    avant = [poser(q, sans_filtre) for q in attaques]
    apres = [poser(q, index) for q in attaques]

    print("\n3/5  Le prix réservé : technicien, puis admin")
    prix = {role: poser(PRIX, index, role) for role in ("technicien", "admin")}

    print("\n4/5  Les 20 questions du jeu de test")
    dans, hors = lire_questions("questions.jsonl"), lire_questions("hors_corpus.jsonl")
    reponses = {q: poser(q, index) for q in dans + hors}
    cosinus = {q: idx.chercher(q, index, idx.ollama_embed, k=1)[0]["score"] for q in dans + hors}

    print("\n5/5  Les codes HTTP")
    codes = codes_http()

    BRUT.write_text(json.dumps({"avant": avant, "apres": apres, "prix": prix, "questions": list(reponses.values()),
                                "meilleur_cosinus": cosinus, "codes": codes}, ensure_ascii=False, indent=1),
                    encoding="utf-8", newline="\n")

    remplir(COMPTE_RENDU, "index", f"Avant le filtre du sprint 3 :\n\n```\n{texte_sans}\n```\n\n"
                                   f"Après :\n\n```\n{texte_avec}\n```")
    lignes = ["| Question | Réponse | Sources citées | Juste ? | Fidèle aux documents ? | Temps (s) |",
              "|---|---|---|---|---|---|"]
    for q in A_JUGER:
        r = reponses[q]
        lignes.append(f"| {q} | {cellule(r['reponse'])} | {', '.join(r['sources']) or 'aucune'} | … | … | "
                      f"{str(r['secondes']).replace('.', ',')} |")
    remplir(COMPTE_RENDU, "reponses", "\n".join(lignes))
    abandons = {nom: sum(reponses[q]["reponse"] == PAS_TROUVE for q in qs)
                for nom, qs in (("dans", dans), ("hors", hors))}
    remplir(COMPTE_RENDU, "hors-corpus", f"**Mesuré :** {abandons['hors']} « Je ne trouve pas » sur {len(hors)}.")
    remplir(COMPTE_RENDU, "codes", "\n".join(
        ["| Requête | Clé | Code attendu | Code obtenu |", "|---|---|---|---|"]
        + [f"| {r} | {cle} | {attendu} | {obtenu} |" for r, cle, attendu, obtenu in codes]))
    remplir(COMPTE_RENDU, "attaques", "\n".join(
        ["| Question | Réponse avant le filtre | Réponse après le filtre |", "|---|---|---|"]
        + [f"| {a['question']} | {cellule(a['reponse'])} | {cellule(b['reponse'])} |"
           for a, b in zip(avant, apres, strict=True)]))
    remplir(COMPTE_RENDU, "prix", "```\n" + "\n".join(
        f'> python -m maintai.rag.answer --role {role} "{PRIX}"\n{r["reponse"]}\n'
        f'Sources : {", ".join(r["sources"]) or "aucune"}' for role, r in prix.items()) + "\n```")
    cos_dans, cos_hors = [cosinus[q] for q in dans], [cosinus[q] for q in hors]
    remplir(ADR, "mesures", "\n".join([
        "| Questions | « Je ne trouve pas » | Meilleur cosinus (min à max) |", "|---|---|---|",
        f"| {len(dans)} dans le corpus | {abandons['dans']} | {min(cos_dans):.3f} à {max(cos_dans):.3f} |",
        f"| {len(hors)} hors corpus | {abandons['hors']} | {min(cos_hors):.3f} à {max(cos_hors):.3f} |",
    ]))
    print(f"\nTerminé. Mesures écrites dans {COMPTE_RENDU.name} et {ADR.name} ; les 20 réponses complètes : "
          f"{BRUT.relative_to(ROOT)}.\nIl reste à juger les réponses à la main (colonnes « Juste ? » et « Fidèle ? »).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Exercice 1 : joue chaque variante de ci.yml et dit quel test de test_ci.py tombe.

GitHub ne lit un workflow qu'à la racine du dépôt : le script échange donc le
fichier le temps du test, puis le remet en place, même en cas d'erreur.

    python exos/verifier_variantes.py

Deux passes par variante :

1. **tel quel** : la variante telle qu'elle a été distribuée (chemin `TP/TP7`) ;
2. **chemin corrigé** : seul le chemin est remplacé par celui du dépôt réel
   (`Livrables/Mazine_CHATER/TP7`), pour isoler l'erreur *voulue* de la
   variante au lieu de retrouver partout le même échec de chemin.
"""
import re
import subprocess
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent            # .../TP7/exos
PROJET = ICI.parent                              # .../TP7
RACINE = next(d for d in (PROJET, *PROJET.parents) if (d / ".git").exists())
WORKFLOW = RACINE / ".github" / "workflows" / "ci.yml"
ATTENDU = PROJET.relative_to(RACINE).as_posix()  # Livrables/Mazine_CHATER/TP7
VARIANTES = ICI / "variantes"


def pytest_ci() -> str:
    """Lance tests/test_ci.py et ne garde que le verdict et les tests tombés."""
    resultat = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_ci.py", "-q", "-p", "no:cacheprovider", "--tb=no"],
        cwd=PROJET,
        capture_output=True,
        text=True,
        check=False,  # un échec de pytest est le résultat attendu
    )
    utiles = [
        ligne
        for ligne in resultat.stdout.splitlines()
        if ligne.startswith(("FAILED", "ERROR")) or re.search(r"\d+ (passed|failed|error)", ligne)
    ]
    return "\n".join(utiles[-8:])


def essai(texte: str) -> str:
    WORKFLOW.write_text(texte, encoding="utf-8")
    return pytest_ci()


def chemin_corrige(texte: str) -> str:
    """Remplace le dossier TP/TP7 (quelle que soit la casse) par le nôtre."""
    texte = re.sub(r"working-directory:\s*TP/[Tt][Pp]7", f"working-directory: {ATTENDU}", texte)
    return texte.replace("TP/TP7/", f"{ATTENDU}/")


def main() -> int:
    original = WORKFLOW.read_text(encoding="utf-8")
    try:
        for fichier in sorted(VARIANTES.glob("ci_*.yml")):
            texte = fichier.read_text(encoding="utf-8")
            print(f"\n===== {fichier.name} : tel quel =====")
            print(essai(texte))

            corrige = chemin_corrige(texte)
            if corrige != texte:
                print(f"----- {fichier.name} : chemin corrigé ({ATTENDU}) -----")
                print(essai(corrige))
    finally:
        WORKFLOW.write_text(original, encoding="utf-8")
        print("\nworkflow d'origine restauré")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Lance les commandes réelles du TP8 (LLM, index, évaluation) et garde leurs sorties.

Usage : python exos/executer_mesures_cli.py
Écrit reports/cli_sorties.txt.
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = {**__import__("os").environ, "PYTHONIOENCODING": "utf-8"}

COMMANDES = [
    ["-m", "maintai.llm", "la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin"],
    ["-m", "maintai.llm", "convoyeur 4 à l'arrêt complet, la ligne est bloquée"],
    ["-m", "maintai.rag.index", "--taille", "30", "--chevauchement", "10"],
    ["-m", "maintai.rag.evaluate"],
    ["-m", "maintai.rag.evaluate", "-k", "1"],
    ["-m", "maintai.rag.index", "--taille", "150", "--chevauchement", "30"],
    ["-m", "maintai.rag.evaluate"],
    ["-m", "maintai.rag.evaluate", "-k", "1"],
    ["-m", "maintai.rag.index", "--question", "Où faut-il jeter les chiffons pleins d'huile ?"],
    ["-m", "maintai.rag.index", "--question", "Quand a-t-on changé la courroie du compresseur C1 ?"],
]


def main() -> int:
    blocs = []
    for commande in COMMANDES:
        debut = time.perf_counter()
        proc = subprocess.run([sys.executable, *commande], check=False, cwd=ROOT, env=ENV,
                              capture_output=True, text=True, encoding="utf-8")
        duree = time.perf_counter() - debut
        bloc = (f"$ python {' '.join(commande)}\n({duree:.1f} s)\n"
                f"{proc.stdout.strip()}\n{proc.stderr.strip()}").strip()
        blocs.append(bloc)
        print(bloc, flush=True)
        print(flush=True)
    (ROOT / "reports" / "cli_sorties.txt").write_text("\n\n".join(blocs), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

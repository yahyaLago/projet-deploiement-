"""Exercice 1 : teste chaque variante cassée de ci.yml avec tests/test_ci.py.

Usage (depuis TP/TP7) : python exos/verifier_variantes.py
Le ci.yml du dépôt est remis en place à la fin, même en cas d'erreur.
"""
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent          # TP/TP7
REPO = next(d for d in (PROJECT, *PROJECT.parents) if (d / ".git").exists())
CI = REPO / ".github" / "workflows" / "ci.yml"
VARIANTES = sorted((PROJECT / "exos" / "variantes").glob("ci_*.yml"))


def run_test_ci() -> str:
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_ci.py", "-q", "--no-header", "-p", "no:warnings"],
        cwd=PROJECT, capture_output=True, text=True, check=False,   # un échec est attendu
    )
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR")) or " passed" in ln or " failed" in ln]
    return "\n".join(lines)


def main() -> int:
    backup = CI.read_bytes()
    try:
        for v in VARIANTES:
            shutil.copyfile(v, CI)
            print(f"===== {v.name} =====")
            print(run_test_ci())
    finally:
        CI.write_bytes(backup)
    print("===== ci.yml d'origine =====")
    print(run_test_ci())
    return 0


if __name__ == "__main__":
    sys.exit(main())

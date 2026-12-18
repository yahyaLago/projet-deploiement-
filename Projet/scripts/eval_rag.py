"""Lance l'evaluation de la recherche documentaire sans installer le paquet.

Equivalent de `python -m predimaint.rag_eval` depuis la racine du projet,
utilise par la CI et par l'etage DVC `eval_rag` :

    python scripts/eval_rag.py
    python scripts/eval_rag.py --out reports/rag_metrics.json --min-hit3 0.8
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from predimaint.rag_eval import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

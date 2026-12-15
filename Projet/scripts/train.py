"""Lance l'entrainement sans avoir a installer le paquet ni a regler PYTHONPATH.

Equivalent de `python -m predimaint.train` depuis la racine du projet, pratique
pour le pipeline DVC et pour un premier essai en local :

    python scripts/train.py --data data/raw/ai4i2020.csv
    python scripts/train.py --synthetic
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from predimaint.train import main  # noqa: E402

if __name__ == "__main__":
    main()

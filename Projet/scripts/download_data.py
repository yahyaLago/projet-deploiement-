"""Telecharge le jeu AI4I 2020 depuis l'UCI et l'ecrit dans data/raw/.

Le code de telechargement vit dans `predimaint.telechargement` : il est
partage avec `predimaint.prepare`, qui equipe une machine propre (Docker).
Ce script reste l'entree utilisee par l'etape DVC `download`.

Usage :
    python scripts/download_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from predimaint.telechargement import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

"""Telecharge le jeu AI4I 2020 depuis l'UCI et l'ecrit dans data/raw/.

Pourquoi un script plutot qu'un commit du CSV :
- le depot reste leger et lisible ;
- n'importe qui peut verifier l'origine et la version des donnees ;
- l'empreinte SHA-256 detecte une archive corrompue ou remplacee.

Usage :
    python scripts/download_data.py
"""

from __future__ import annotations

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = (
    "https://archive.ics.uci.edu/static/public/601/"
    "ai4i+2020+predictive+maintenance+dataset.zip"
)
SHA256_ATTENDU = "f601f14294bcf190f9d720676b7f0aea46a26cde9ab8ebc7b4f8174d9d26b252"

RACINE = Path(__file__).resolve().parents[1]
DESTINATION = RACINE / "data" / "raw" / "ai4i2020.csv"


def main() -> int:
    destination = DESTINATION
    destination.parent.mkdir(parents=True, exist_ok=True)

    print(f"Telechargement : {URL}")
    try:
        with urllib.request.urlopen(URL, timeout=60) as reponse:
            archive = reponse.read()
    except OSError as erreur:
        print(f"Echec du telechargement : {erreur}", file=sys.stderr)
        print(
            "Sans reseau, utilisez le jeu synthetique : "
            "python -m predimaint.train --synthetic",
            file=sys.stderr,
        )
        return 1

    empreinte = hashlib.sha256(archive).hexdigest()
    if empreinte != SHA256_ATTENDU:
        print(
            "Attention : l'empreinte ne correspond pas a celle attendue.\n"
            f"  attendu : {SHA256_ATTENDU}\n"
            f"  obtenu  : {empreinte}\n"
            "L'archive a peut-etre change ; verifiez la source avant de continuer.",
            file=sys.stderr,
        )
        return 2

    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        csv = next((n for n in zf.namelist() if n.lower().endswith(".csv")), None)
        if csv is None:
            print("Aucun CSV dans l'archive.", file=sys.stderr)
            return 3
        destination.write_bytes(zf.read(csv))

    lignes = sum(1 for _ in destination.open("rb")) - 1
    print(f"Ecrit : {destination} ({lignes} lignes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Telechargement verifie du jeu AI4I 2020 depuis l'UCI.

Pourquoi ne pas committer le CSV :
- le depot reste leger et lisible ;
- n'importe qui peut verifier l'origine et la version des donnees ;
- l'empreinte SHA-256 detecte une archive corrompue ou remplacee.

Deux sources officielles UCI sont essayees dans l'ordre : l'archive ZIP
(verifiee par SHA-256) puis le CSV direct (meme contenu, verifie lui aussi),
car certains reseaux (CI, hebergeurs) bloquent l'une ou l'autre.

Le module est appele par `scripts/download_data.py` (etape DVC) et par
`predimaint.prepare` (preparation automatique sur une machine propre).

Usage direct :
    python -m predimaint.telechargement
"""

from __future__ import annotations

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

from .config import RACINE

DESTINATION = RACINE / "data" / "raw" / "ai4i2020.csv"

# Certains reseaux (CI, hebergeurs) refusent l'agent par defaut de urllib :
# un en-tete de navigateur evite le blocage.
EN_TETES = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    )
}

URL_ARCHIVE = (
    "https://archive.ics.uci.edu/static/public/601/"
    "ai4i+2020+predictive+maintenance+dataset.zip"
)
SHA256_ARCHIVE = "f601f14294bcf190f9d720676b7f0aea46a26cde9ab8ebc7b4f8174d9d26b252"

URL_CSV = "https://archive.ics.uci.edu/ml/machine-learning-databases/00601/ai4i2020.csv"
SHA256_CSV = "dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e"

# Empreinte du CSV final, quelle que soit la source utilisee.
SHA256_ATTENDU = SHA256_CSV


def _telecharger(url: str) -> bytes:
    """Telecharge une URL UCI avec un en-tete de navigateur."""
    requete = urllib.request.Request(url, headers=EN_TETES)
    with urllib.request.urlopen(requete, timeout=60) as reponse:
        return reponse.read()


def _csv_depuis_archive(archive: bytes) -> bytes | None:
    """Verifie l'archive ZIP puis en extrait le CSV (None si inattendue)."""
    if hashlib.sha256(archive).hexdigest() != SHA256_ARCHIVE:
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            nom = next((n for n in zf.namelist() if n.lower().endswith(".csv")), None)
            if nom is None:
                return None
            return zf.read(nom)
    except zipfile.BadZipFile:
        return None


def telecharger_ai4i(destination: str | Path = DESTINATION) -> int:
    """Telecharge et verifie AI4I vers `destination`.

    Code de sortie : 0 si le fichier est ecrit, 1 si le reseau manque,
    2 si l'empreinte SHA-256 ne correspond pas.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    csv: bytes | None = None

    print(f"Telechargement : {URL_ARCHIVE}")
    try:
        csv = _csv_depuis_archive(_telecharger(URL_ARCHIVE))
        if csv is None:
            print(
                "Archive inattendue (empreinte ou contenu) : essai du CSV direct.",
                file=sys.stderr,
            )
    except OSError as erreur:
        print(
            f"Archive indisponible ({erreur}) : essai du CSV direct.",
            file=sys.stderr,
        )

    if csv is None:
        print(f"Telechargement : {URL_CSV}")
        try:
            csv = _telecharger(URL_CSV)
        except OSError as erreur:
            print(f"Echec du telechargement : {erreur}", file=sys.stderr)
            print(
                "Sans reseau, utilisez le jeu synthetique : "
                "python -m predimaint.train --synthetic",
                file=sys.stderr,
            )
            return 1

    empreinte = hashlib.sha256(csv).hexdigest()
    if empreinte != SHA256_ATTENDU:
        print(
            "Attention : l'empreinte ne correspond pas a celle attendue.\n"
            f"  attendu : {SHA256_ATTENDU}\n"
            f"  obtenu  : {empreinte}\n"
            "Le fichier a peut-etre change ; verifiez la source avant de continuer.",
            file=sys.stderr,
        )
        return 2

    destination.write_bytes(csv)
    lignes = sum(1 for _ in destination.open("rb")) - 1
    print(f"Ecrit : {destination} ({lignes} lignes)")
    return 0


def main() -> int:
    """Point d'entree en ligne de commande."""
    return telecharger_ai4i(DESTINATION)


if __name__ == "__main__":
    raise SystemExit(main())

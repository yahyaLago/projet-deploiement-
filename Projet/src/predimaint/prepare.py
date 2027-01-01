"""Preparation automatique du modele sur une machine propre (service prepare).

`docker compose up` ne doit pas echouer parce que `models/model.joblib` ou
`data/raw/ai4i2020.csv` manquent : ces fichiers sont hors Git et se recreent
localement. Le service `prepare` de `docker-compose.yml` appelle ce module
avant de demarrer l'API :

1. si `models/model.joblib` existe deja, il ne fait rien ;
2. sinon il telecharge AI4I 2020 (empreinte SHA-256 verifiee) ;
3. si le reseau manque, il retombe sur le jeu synthetique (8 000 cycles) ;
4. il entraine avec `python -m predimaint.train --no-mlflow` et ecrit le
   bundle dans `models/`.

Usage :
    python -m predimaint.prepare
    python -m predimaint.prepare --model-path models/model.joblib
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from .config import RACINE, get_settings
from .telechargement import telecharger_ai4i

# Repli hors ligne : meme ordre de grandeur que les 8 000 cycles
# d'entrainement du jeu reel.
N_SYNTHETIQUE = 8_000


def _resoudre(chemin: str | Path) -> Path:
    """Un chemin relatif se lit depuis la racine du projet (comme dans Docker)."""
    chemin = Path(chemin)
    return chemin if chemin.is_absolute() else RACINE / chemin


def commande_entrainement(
    model_path: str | Path,
    data_path: str | Path,
    *,
    python: str | None = None,
    telecharger: Callable[[Path], int] = telecharger_ai4i,
) -> list[str]:
    """Prepare les donnees si besoin et renvoie la commande d'entrainement."""
    model_path = Path(model_path)
    data_path = Path(data_path)

    if not data_path.exists():
        print(f"Donnees absentes : telechargement de AI4I vers {data_path}")
        code = telecharger(data_path)
        if code != 0 or not data_path.exists():
            print("Telechargement impossible : repli sur le jeu synthetique.")

    executable = python or sys.executable
    commande = [
        executable,
        "-m",
        "predimaint.train",
        "--model-dir",
        str(model_path.parent),
        "--no-mlflow",
    ]
    if data_path.exists():
        commande += ["--data", str(data_path)]
    else:
        commande += ["--synthetic", "--n-synthetic", str(N_SYNTHETIQUE)]
    return commande


def assurer_modele(
    model_path: str | Path,
    data_path: str | Path,
    *,
    python: str | None = None,
    telecharger: Callable[[Path], int] = telecharger_ai4i,
    lancer: Callable[..., object] | None = None,
) -> int:
    """Cree le modele s'il manque ; renvoie 0 si le bundle est pret."""
    model_path = Path(model_path)
    if model_path.exists():
        print(f"Modele deja present : {model_path}")
        return 0

    commande = commande_entrainement(
        model_path, data_path, python=python, telecharger=telecharger
    )
    print("Entrainement : " + " ".join(commande))
    executeur = lancer or subprocess.run
    executeur(commande, check=True)
    if not model_path.exists():
        print(f"Echec : {model_path} n'a pas ete produit.", file=sys.stderr)
        return 1
    print(f"Modele pret : {model_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Point d'entree du service `prepare` (docker compose)."""
    parser = argparse.ArgumentParser(
        description="Prepare les donnees et le modele s'ils manquent."
    )
    parser.add_argument("--model-path", type=Path, help="bundle a produire")
    parser.add_argument("--data-path", type=Path, help="CSV AI4I a utiliser")
    args = parser.parse_args(argv)
    reglages = get_settings()
    model_path = _resoudre(args.model_path or reglages.model_path)
    data_path = _resoudre(args.data_path or reglages.data_path)
    return assurer_modele(model_path, data_path)


if __name__ == "__main__":
    raise SystemExit(main())

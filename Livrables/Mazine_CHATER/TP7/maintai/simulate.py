"""Envoie des relevés à l'API pour remplir le journal des prédictions.

    python -m maintai.simulate --key demo123
    python -m maintai.simulate --key demo123 --hotter 15
    python -m maintai.simulate --url http://192.168.1.20:8000 --key demo123

`--hotter` ajoute des degrés à toutes les températures : le journal se remplit
alors de relevés qui ne ressemblent plus à l'entraînement, ce qui permet de
voir `python -m maintai.drift` passer au rouge.
"""
import argparse
import os
import sys

from maintai.client import MaintaiClient
from maintai.config import FEATURES
from maintai.dataset import make_dataset


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m maintai.simulate")
    parser.add_argument(
        "--url", default=os.getenv("MAINTAI_API_URL", "http://localhost:8000")
    )
    parser.add_argument("--key", default=os.getenv("MAINTAI_API_KEY"))
    parser.add_argument("--n", type=int, default=50, help="nombre de relevés envoyés")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument(
        "--hotter", type=float, default=0.0, help="degrés ajoutés à chaque température"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or [])
    releves = make_dataset(args.n, args.seed)[FEATURES]
    if args.hotter:
        releves["temperature_c"] = (releves["temperature_c"] + args.hotter).clip(upper=150)

    api = MaintaiClient(args.url, api_key=args.key)
    alertes = sum(api.predict(releve)["alert"] for releve in releves.to_dict("records"))
    print(f"{args.n} relevés envoyés à {args.url} : {alertes} alertes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

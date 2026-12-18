"""Chargement des donnees AI4I 2020 et generateur synthetique.

Deux sources, volontairement :
- `load_ai4i` lit le vrai fichier UCI telecharge par `scripts/download_data.py` ;
- `make_synthetic` fabrique un jeu de meme forme, avec les memes mecanismes
  de panne, pour que les tests tournent sans reseau ni fichier de donnees.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from .features import add_features

# Colonnes du CSV officiel -> noms snake_case utilises partout dans le code.
COLONNES = {
    "UDI": "udi",
    "Product ID": "product_id",
    "Type": "product_type",
    "Air temperature [K]": "air_temperature_k",
    "Process temperature [K]": "process_temperature_k",
    "Rotational speed [rpm]": "rotational_speed_rpm",
    "Torque [Nm]": "torque_nm",
    "Tool wear [min]": "tool_wear_min",
    "Machine failure": "machine_failure",
}

COLONNES_REQUISES = list(COLONNES.values())


def load_ai4i(path: str | Path) -> pd.DataFrame:
    """Charge le CSV AI4I et renomme les colonnes.

    Les 5 colonnes de mode de panne (TWF, HDF, PWF, OSF, RNF) sont ignorees :
    elles decrivent la cause de la panne et ne sont pas connues au moment de
    la prediction. Les garder comme variables serait une fuite de donnees.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Jeu de donnees introuvable : {path}\n"
            "Lancez : python scripts/download_data.py"
        )

    df = pd.read_csv(path)
    manquantes = [c for c in COLONNES if c not in df.columns]
    if manquantes:
        raise ValueError(f"Colonnes absentes du CSV : {manquantes}")

    df = df.rename(columns=COLONNES)
    df["machine_failure"] = df["machine_failure"].astype(int)
    return df[COLONNES_REQUISES]


def empreinte_donnees(df: pd.DataFrame) -> str:
    """Empreinte SHA-256 du contenu du tableau (colonnes + valeurs).

    Le TP5 journalisait le MD5 du fichier CSV. Ici l'entrainement peut aussi
    tourner sur un jeu synthetique, sans fichier : on empreinte donc le tableau
    lui-meme. Deux executions sur les memes donnees donnent la meme empreinte ;
    une valeur ou une colonne qui change donne une empreinte differente.
    """
    hachage = hashlib.sha256()
    hachage.update("\x1f".join(str(colonne) for colonne in df.columns).encode("utf-8"))
    valeurs = pd.util.hash_pandas_object(df, index=False).to_numpy().astype("<u8")
    hachage.update(valeurs.tobytes())
    return hachage.hexdigest()


def make_synthetic(n: int = 2_000, seed: int = 7) -> pd.DataFrame:
    """Fabrique un jeu AI4I-like pour les tests et les demos hors ligne.

    Les mecanismes imitent ceux du vrai jeu : usure excessive, dissipation
    thermique insuffisante, puissance hors plage, surcharge, panne aleatoire.
    Le but n'est pas un réalisme parfait, mais d'avoir des classes separees par
    des interactions, comme dans les vraies donnees.
    """
    rng = np.random.default_rng(seed)

    product_type = rng.choice(["L", "M", "H"], size=n, p=[0.5, 0.3, 0.2])
    air = rng.normal(300.0, 2.0, n)
    process = air + rng.normal(10.0, 1.2, n)
    rpm = np.clip(rng.normal(1_500.0, 150.0, n), 1_000.0, 2_900.0)
    torque = np.clip(rng.normal(40.0, 10.0, n), 4.0, 80.0)
    wear = rng.uniform(0.0, 250.0, n)
    # Les produits H s'usent un peu moins vite dans le jeu reel.
    wear = np.where(product_type == "H", wear * 0.7, wear)

    temp_diff = process - air
    power = torque * rpm * (2 * np.pi / 60)

    twf = (wear > 200) & (rng.random(n) < 0.35)
    hdf = (temp_diff < 8.6) & (rpm < 1_380)
    pwf = (power < 3_500) | (power > 9_000)
    osf = (wear * torque) > 11_000
    rnf = rng.random(n) < 0.001
    failure = (twf | hdf | pwf | osf | rnf).astype(int)

    return pd.DataFrame(
        {
            "udi": np.arange(1, n + 1),
            "product_id": [f"SYN{ i:05d}" for i in range(n)],
            "product_type": product_type,
            "air_temperature_k": air.round(1),
            "process_temperature_k": process.round(1),
            "rotational_speed_rpm": rpm.round(0).astype(int),
            "torque_nm": torque.round(1),
            "tool_wear_min": wear.round(0).astype(int),
            "machine_failure": failure,
        }
    )


def split_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Separe les variables de la cible, dans l'ordre attendu par le modele."""
    enrichi = add_features(df)
    from .features import FEATURES  # import local pour eviter un cycle

    return enrichi[FEATURES], enrichi["machine_failure"].astype(int)

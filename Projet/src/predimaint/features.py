"""Construction des variables a partir d'un releve brut.

Deux variables sont ajoutees, et elles portent une partie du signal :
- `temp_diff_k` : ecart entre temperature processus et temperature air ;
- `power_w` : puissance mecanique approximative, couple x vitesse angulaire.

Le type de produit est encode en indicatrices (`type_M`, `type_H`, reference
`L`) : un encodage ordinal supposerait une distance lineaire entre L, M et H,
ce qui n'a pas de sens physique. L'ordre des colonnes est fige par FEATURES :
le modele et l'API doivent produire exactement le meme vecteur.
"""

from __future__ import annotations

import math

import pandas as pd

from .schemas import SensorReading

# Ordre exact attendu par le modele entraine.
FEATURES: list[str] = [
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "temp_diff_k",
    "power_w",
    "wear_torque",
    "type_M",
    "type_H",
]

# Variables brutes, sans ingénierie : elles servent de baseline « simple »,
# pour verifier que l'ingenierie de variables apporte vraiment quelque chose.
FEATURES_BRUTES: list[str] = [
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "type_M",
    "type_H",
]


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute les variables derivees et les indicatrices de type."""
    out = df.copy()

    out["temp_diff_k"] = out["process_temperature_k"] - out["air_temperature_k"]
    # Puissance (W) = couple (N.m) * vitesse angulaire (rad/s).
    out["power_w"] = out["torque_nm"] * out["rotational_speed_rpm"] * (2 * math.pi / 60)
    # Contrainte mecanique : usure x couple. C'est la variable qui porte le
    # mieux le mode de panne « surcharge » (OSF) du jeu AI4I.
    out["wear_torque"] = out["tool_wear_min"] * out["torque_nm"]

    produit = out["product_type"].astype(str).str.upper()
    out["type_M"] = (produit == "M").astype(int)
    out["type_H"] = (produit == "H").astype(int)

    return out


def reading_to_frame(reading: SensorReading) -> pd.DataFrame:
    """Transforme un `SensorReading` en une ligne de variables, dans l'ordre."""
    raw = pd.DataFrame(
        [
            {
                "product_type": reading.product_type,
                "air_temperature_k": reading.air_temperature_k,
                "process_temperature_k": reading.process_temperature_k,
                "rotational_speed_rpm": reading.rotational_speed_rpm,
                "torque_nm": reading.torque_nm,
                "tool_wear_min": reading.tool_wear_min,
            }
        ]
    )
    return add_features(raw)[FEATURES]

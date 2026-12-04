"""Exercice 2 : combien de relevés chauds pour déclencher l'alarme de dérive ?

Formule : n relevés normaux (moyenne ≈ 59,8 °C) puis k relevés +15 °C, écart-type de référence 10 °C.
    e(k) = 15 k / (10 (n + k)) = 1,5 k / (n + k)    > 0,5   <=>   k > n / 2

Ce script compare la formule à l'écart exact que verra drift, calculé sur les mêmes relevés que simulate
(make_dataset(n, seed=1) puis make_dataset(k, seed=2) + 15 °C), sans passer par l'API.

Usage (depuis TP/TP7) : python exos/formule.py
"""
import pandas as pd

from maintai.config import get_settings
from maintai.data import load_data
from maintai.dataset import make_dataset
from maintai.drift import LIMIT, mean_shift


def formula(n: int, k: int) -> float:
    return 1.5 * k / (n + k)


def measured(reference: pd.Series, n: int, k: int) -> float:
    normal = make_dataset(n, seed=1)["temperature_c"]
    hot = make_dataset(k, seed=2)["temperature_c"] + 15
    return mean_shift(reference, pd.concat([normal, hot]))


def smallest_k(n: int, shift) -> int:
    k = 1
    while shift(n, k) <= LIMIT:
        k += 1
    return k


def main() -> None:
    ref = load_data(get_settings().data_path)["temperature_c"]
    print(f"référence : {len(ref)} relevés, moyenne {ref.mean():.2f} °C, écart-type {ref.std():.2f} °C")
    for n in (50, 500):
        k_f = smallest_k(n, formula)
        k_m = smallest_k(n, lambda n_, k_: measured(ref, n_, k_))
        print(f"\n{n} relevés normaux : plus petit k par la formule = {k_f}, par les relevés réels = {k_m}")
        for k in sorted({k_f - 1, k_f, k_m - 1, k_m}):
            print(f"  k = {k:>3} : formule {formula(n, k):.3f}   relevés réels {measured(ref, n, k):.3f}")
        normal = make_dataset(n, seed=1)["temperature_c"]
        print(f"  moyenne des {n} relevés normaux : {normal.mean():.2f} °C "
              f"(écart à la référence : {normal.mean() - ref.mean():+.2f} °C)")


if __name__ == "__main__":
    main()

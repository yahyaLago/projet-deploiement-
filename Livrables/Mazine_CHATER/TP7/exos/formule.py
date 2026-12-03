"""Exercice 2 : combien de relevés chauds faut-il pour déclencher l'alarme ?

Le journal est vide, on envoie 50 relevés normaux puis k relevés à +15 °C.
La moyenne des relevés reçus est donc :

    m(k) = (50 * 59,8 + k * (59,8 + 15)) / (50 + k) = 59,8 + 15k / (50 + k)

et l'écart en écarts-types (σ = 10 °C à l'entraînement) :

    e(k) = 15k / (10 * (50 + k)) = 1,5k / (50 + k)

L'alarme se déclenche quand e(k) > 0,5. Ce script imprime la table et le plus
petit k. La mesure réelle se fait avec l'API (voir EXERCICES.md).

    python exos/formule.py
"""
import sys


def ecart(k: int, normaux: int = 50, hausse: float = 15.0, sigma: float = 10.0) -> float:
    return hausse * k / (sigma * (normaux + k))


def main() -> int:
    print(f"{'k':>4} {'ecart theorique':>16} {'alarme (> 0,5)':>15}")
    premier = None
    for k in (10, 20, 24, 25, 26, 30, 40, 50, 100):
        valeur = ecart(k)
        alarme = valeur > 0.5
        if alarme and premier is None:
            premier = k
        print(f"{k:>4} {valeur:>16.3f} {'oui' if alarme else 'non':>15}")
    print(f"\nplus petit k qui declenche l'alarme : {premier}")
    print(f"  e({premier}) = {ecart(premier):.4f} ; e({premier - 1}) = {ecart(premier - 1):.4f}")
    print("\nAvec 500 relevés normaux au lieu de 50 :")
    for k in (200, 250, 251, 300, 500):
        valeur = ecart(k, normaux=500)
        print(f"  k={k:>3} -> {valeur:.3f} {'alarme' if valeur > 0.5 else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""TP10 : mesurer le modele autrement qu'avec l'exactitude.

On donne un prix aux erreurs :
- une panne ratee (faux negatif, FN) coute 10 000 DH ;
- une fausse alerte (faux positif, FP) coute 1 500 DH.

Le seuil d'alerte se choisit alors sur le cout total, et non sur le F1 qui
compte les deux erreurs comme si elles coutaient pareil.

Usage : python -m maintai.evaluation
"""
from __future__ import annotations

import joblib

from maintai.config import FEATURES, get_settings
from maintai.data import load_data, split

# Couts par defaut (DH) : une panne ratee est bien plus grave qu'une fausse alerte.
COUT_PANNE = 10_000
COUT_ALERTE = 1_500

# Seuils affiches par le tableau : de 0,05 a 0,95 par pas de 0,05.
SEUILS = [round(0.05 * i, 2) for i in range(1, 20)]


def matrice_confusion(y_vrai, proba, seuil: float) -> dict[str, int]:
    """Compte les quatre cas : vrais positifs, faux positifs, faux negatifs, vrais negatifs.

    Une alerte est emise quand la probabilite est superieure ou egale au seuil.
    """
    vp = fp = fn = vn = 0
    for vrai, p in zip(y_vrai, proba, strict=True):
        alerte = p >= seuil
        if alerte and vrai:
            vp += 1
        elif alerte and not vrai:
            fp += 1
        elif not alerte and vrai:
            fn += 1
        else:
            vn += 1
    return {"vp": vp, "fp": fp, "fn": fn, "vn": vn}


def metriques(m: dict) -> dict[str, float]:
    """Rappel, precision et F1 a partir de la matrice de confusion ; 0.0 si division par 0.

    rappel = vp / (vp + fn) ; precision = vp / (vp + fp) ;
    F1 = 2 x rappel x precision / (rappel + precision) ; arrondi a 3 chiffres.
    """
    vp, fp, fn = m["vp"], m["fp"], m["fn"]
    rappel = vp / (vp + fn) if (vp + fn) else 0.0
    precision = vp / (vp + fp) if (vp + fp) else 0.0
    f1 = 2 * precision * rappel / (precision + rappel) if (precision + rappel) else 0.0
    return {
        "rappel": round(rappel, 3),
        "precision": round(precision, 3),
        "f1": round(f1, 3),
    }


def cout(
    m: dict,
    cout_panne: float = COUT_PANNE,
    cout_alerte: float = COUT_ALERTE,
) -> float:
    """Cout total des erreurs : FN x cout panne + FP x cout fausse alerte."""
    return m["fn"] * cout_panne + m["fp"] * cout_alerte


def seuil_theorique(
    cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE
) -> float:
    """Seuil ou alerter vaut la peine si les probabilites sont justes.

    p x cout_panne > (1 - p) x cout_alerte  =>  p > cout_alerte / (cout_alerte + cout_panne).
    """
    return round(cout_alerte / (cout_alerte + cout_panne), 3)


def balayer(
    y_vrai,
    proba,
    cout_panne: float = COUT_PANNE,
    cout_alerte: float = COUT_ALERTE,
    seuils=SEUILS,
) -> list[dict]:
    """Une ligne par seuil : matrice, rappel, precision, F1 et cout total.

    Les lignes produites sont celles attendues par `meilleur_seuil` et par
    l'affichage de la commande `python -m maintai.evaluation`.
    """
    lignes = []
    for seuil in seuils:
        m = matrice_confusion(y_vrai, proba, seuil)
        met = metriques(m)
        lignes.append(
            {
                "seuil": seuil,
                "vp": m["vp"],
                "fp": m["fp"],
                "fn": m["fn"],
                "vn": m["vn"],
                "rappel": met["rappel"],
                "precision": met["precision"],
                "f1": met["f1"],
                "cout": cout(m, cout_panne, cout_alerte),
            }
        )
    return lignes


def meilleur_seuil(lignes: list[dict]) -> dict:
    """Ligne du seuil le moins cher ; a cout egal, garde le seuil le plus haut."""
    return min(lignes, key=lambda ligne: (ligne["cout"], -ligne["seuil"]))


def tableau_seuils(
    y_vrai,
    proba,
    cout_panne: float = COUT_PANNE,
    cout_alerte: float = COUT_ALERTE,
) -> list[dict]:
    """Alias historique de `balayer` (meme resultat, memes lignes)."""
    return balayer(y_vrai, proba, cout_panne, cout_alerte)


def main() -> None:
    """Affiche le tableau des seuils et le seuil le moins cher sur le jeu de test."""
    settings = get_settings()
    if not settings.model_path.exists():
        raise SystemExit(
            "Modele introuvable : lancez python -m maintai.dataset puis python -m maintai.train."
        )
    df = load_data(settings.data_path)
    _, X_test, _, y_test = split(df)
    model = joblib.load(settings.model_path)
    proba = model.predict_proba(X_test[FEATURES])[:, 1]

    print("seuil  VP   FP   FN   VN    rappel  precision  F1     cout (DH)")
    for ligne in balayer(y_test, proba):
        print(
            f"{ligne['seuil']:.2f}   {ligne['vp']:>3}  {ligne['fp']:>3}  {ligne['fn']:>3}  "
            f"{ligne['vn']:>3}   {ligne['rappel']:.3f}   {ligne['precision']:.3f}      "
            f"{ligne['f1']:.3f}  {ligne['cout']:>9.0f}"
        )
    meilleur = meilleur_seuil(balayer(y_test, proba))
    print(f"\nSeuil theorique : {seuil_theorique():.3f}")
    print(f"Seuil mesure le moins cher : {meilleur['seuil']:.2f} ({meilleur['cout']:.0f} DH)")
    f1_max = max(balayer(y_test, proba), key=lambda ligne: ligne["f1"])
    print(f"Seuil du meilleur F1 : {f1_max['seuil']:.2f} ({f1_max['cout']:.0f} DH)")
    cout_030 = cout(matrice_confusion(y_test, proba, 0.30))
    print(f"Seuil 0,30 (ancien)  : {cout_030:.0f} DH")


if __name__ == "__main__":
    main()

"""TP10 · sprint 1 : choisir le seuil d'alerte par le coût des erreurs, pas par l'exactitude.

Une panne ratée (faux négatif) coûte 10 000 DH ; une fausse alerte (faux positif) coûte 1 500 DH.

Usage : python -m maintai.evaluation
"""
import joblib
import numpy as np

from maintai.config import FEATURES, get_settings
from maintai.data import load_data, split

COUT_PANNE = 10_000                                   # DH, une panne ratée (FN)
COUT_ALERTE = 1_500                                   # DH, une fausse alerte (FP)
SEUILS = [round(0.05 * i, 2) for i in range(1, 20)]   # 0,05 à 0,95


def matrice_confusion(y_vrai, proba, seuil: float) -> dict[str, int]:
    """Les quatre cas ; on alerte quand la probabilité atteint le seuil."""
    vrai = np.asarray(y_vrai).astype(bool)
    alerte = np.asarray(proba) >= seuil
    return {
        "vp": int(np.sum(alerte & vrai)),
        "fp": int(np.sum(alerte & ~vrai)),
        "fn": int(np.sum(~alerte & vrai)),
        "vn": int(np.sum(~alerte & ~vrai)),
    }


def _ratio(a: float, b: float) -> float:
    return a / b if b else 0.0                        # 0 plutôt qu'une division par zéro


def metriques(y_vrai, proba, seuil: float) -> dict[str, float]:
    """Rappel, précision et F1 au seuil, arrondis à 3 décimales."""
    c = matrice_confusion(y_vrai, proba, seuil)
    rappel = _ratio(c["vp"], c["vp"] + c["fn"])
    precision = _ratio(c["vp"], c["vp"] + c["fp"])
    f1 = _ratio(2 * precision * rappel, precision + rappel)
    return {"rappel": round(rappel, 3), "precision": round(precision, 3), "f1": round(f1, 3)}


def cout(y_vrai, proba, seuil: float, cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE) -> float:
    """Ce que les erreurs coûtent à l'atelier : FN × coût d'une panne + FP × coût d'une fausse alerte."""
    c = matrice_confusion(y_vrai, proba, seuil)
    return c["fn"] * cout_panne + c["fp"] * cout_alerte


def seuil_theorique(cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE) -> float:
    """Alerter vaut la peine si p × coût panne > (1 − p) × coût alerte, donc si p > alerte / (alerte + panne)."""
    return round(cout_alerte / (cout_alerte + cout_panne), 3)


def meilleur_seuil(y_vrai, proba, cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE,
                   seuils=SEUILS) -> float:
    """Le seuil le moins cher ; à coût égal, le plus haut (moins d'alertes pour le même prix)."""
    return float(min(seuils, key=lambda s: (cout(y_vrai, proba, s, cout_panne, cout_alerte), -s)))


def tableau_seuils(y_vrai, proba, cout_panne: float = COUT_PANNE, cout_alerte: float = COUT_ALERTE) -> list[dict]:
    """Une ligne par seuil de SEUILS : rappel, précision, F1, coût."""
    return [{"seuil": s, **metriques(y_vrai, proba, s), "cout": cout(y_vrai, proba, s, cout_panne, cout_alerte)}
            for s in SEUILS]


def main() -> None:
    s = get_settings()
    if not s.model_path.exists():
        raise SystemExit("Pas de modèle : lancez python -m maintai.dataset puis python -m maintai.train")
    _, X_test, _, y_test = split(load_data(s.data_path))
    proba = joblib.load(s.model_path).predict_proba(X_test[FEATURES])[:, 1]
    lignes = tableau_seuils(y_test, proba)
    print(f"Jeu de test : {len(y_test)} relevés, {int(np.sum(y_test))} pannes\n")
    print("seuil  rappel  précision  F1     FN   FP   coût (DH)")
    for ligne in lignes:
        c = matrice_confusion(y_test, proba, ligne["seuil"])
        print(f"{ligne['seuil']:.2f}   {ligne['rappel']:.3f}   {ligne['precision']:.3f}      {ligne['f1']:.3f}  "
              f"{c['fn']:>3}  {c['fp']:>3}  {ligne['cout']:>9,.0f}".replace(",", " "))
    meilleur = meilleur_seuil(y_test, proba)
    f1_max = max(lignes, key=lambda ligne: ligne["f1"])
    print(f"\nSeuil théorique      : {seuil_theorique():.3f}")
    print(f"Seuil le moins cher  : {meilleur:.2f} ({cout(y_test, proba, meilleur):,.0f} DH)".replace(",", " "))
    print(f"Seuil du meilleur F1 : {f1_max['seuil']:.2f} ({f1_max['cout']:,.0f} DH)".replace(",", " "))
    print(f"Ancien seuil 0.30    : {cout(y_test, proba, 0.30):,.0f} DH".replace(",", " "))
    print(f"Seuil actuel ({s.threshold:.2f}) : {cout(y_test, proba, s.threshold):,.0f} DH".replace(",", " "))


if __name__ == "__main__":
    main()

"""Tests de la preparation automatique du modele (machine propre / Docker)."""

from __future__ import annotations

from pathlib import Path

from predimaint.prepare import assurer_modele, commande_entrainement


def test_modele_present_ne_relance_rien(tmp_path: Path) -> None:
    modele = tmp_path / "model.joblib"
    modele.write_bytes(b"bundle")

    def lancer(*args, **kwargs):
        raise AssertionError("aucun entrainement ne doit etre lance")

    def telecharger(destination: Path) -> int:
        raise AssertionError("aucun telechargement ne doit etre lance")

    code = assurer_modele(
        modele, tmp_path / "absent.csv", lancer=lancer, telecharger=telecharger
    )
    assert code == 0


def test_donnees_presentes_entraine_sur_ai4i(tmp_path: Path) -> None:
    modele = tmp_path / "models" / "model.joblib"
    donnees = tmp_path / "ai4i2020.csv"
    donnees.write_text("col\n1\n", encoding="utf-8")
    commandes: list[list[str]] = []

    def lancer(commande: list[str], check: bool = False):
        commandes.append(commande)
        modele.parent.mkdir(parents=True, exist_ok=True)
        modele.write_bytes(b"bundle")

    def telecharger(destination: Path) -> int:
        raise AssertionError("les donnees existent deja")

    code = assurer_modele(modele, donnees, lancer=lancer, telecharger=telecharger)
    assert code == 0
    assert len(commandes) == 1
    commande = commandes[0]
    assert commande[:4] == [
        commande[0],
        "-m",
        "predimaint.train",
        "--model-dir",
    ]
    assert str(modele.parent) in commande
    assert "--no-mlflow" in commande
    assert commande[commande.index("--data") + 1] == str(donnees)
    assert "--synthetic" not in commande


def test_sans_donnees_telecharge_puis_entraine(tmp_path: Path) -> None:
    modele = tmp_path / "models" / "model.joblib"
    donnees = tmp_path / "ai4i2020.csv"
    telechargements: list[Path] = []

    def telecharger(destination: Path) -> int:
        telechargements.append(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("col\n1\n", encoding="utf-8")
        return 0

    def lancer(commande: list[str], check: bool = False):
        assert "--data" in commande
        modele.parent.mkdir(parents=True, exist_ok=True)
        modele.write_bytes(b"bundle")

    code = assurer_modele(modele, donnees, lancer=lancer, telecharger=telecharger)
    assert code == 0
    assert telechargements == [donnees]


def test_sans_reseau_repli_sur_le_synthetique(tmp_path: Path) -> None:
    modele = tmp_path / "models" / "model.joblib"
    donnees = tmp_path / "ai4i2020.csv"
    vues: list[list[str]] = []

    def telecharger(destination: Path) -> int:
        return 1

    def lancer(commande: list[str], check: bool = False):
        vues.append(commande)
        modele.parent.mkdir(parents=True, exist_ok=True)
        modele.write_bytes(b"bundle")

    code = assurer_modele(modele, donnees, lancer=lancer, telecharger=telecharger)
    assert code == 0
    assert "--synthetic" in vues[0]
    assert "--data" not in vues[0]


def test_commande_sans_telechargement_si_donnees_presentes(tmp_path: Path) -> None:
    donnees = tmp_path / "ai4i2020.csv"
    donnees.write_text("col\n1\n", encoding="utf-8")

    commande = commande_entrainement(tmp_path / "model.joblib", donnees)
    assert commande[1:3] == ["-m", "predimaint.train"]
    assert "--data" in commande

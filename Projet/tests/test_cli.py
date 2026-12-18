"""Tests de la commande `predimaint-predict` et du paquet installable (TP4)."""

from __future__ import annotations

import tomllib

import pytest

from predimaint.cli import main
from predimaint.config import RACINE, VERSION

# Un releve de type M dans les plages nominales.
RELEVE = ["M", "298.1", "308.6", "1551", "42.8", "0"]


def test_cli_affiche_la_probabilite(modele_path, capsys):
    assert main([*RELEVE, "--model", str(modele_path)]) == 0
    sortie = capsys.readouterr().out
    assert "Probabilite de panne" in sortie
    assert "Seuil" in sortie
    assert "mode probable" in sortie


def test_cli_sans_modele_explique_ou_chercher(tmp_path, capsys):
    chemin = tmp_path / "absent.joblib"
    assert main([*RELEVE, "--model", str(chemin)]) == 1
    erreur = capsys.readouterr().err
    assert "Modele introuvable" in erreur
    assert "--model" in erreur


def test_cli_refuse_un_releve_hors_bornes(capsys):
    # 100 K est sous la borne physique de 250 K : meme validation que l'API.
    assert main(["M", "100", "308.6", "1551", "42.8", "0"]) == 2
    assert "Releve invalide" in capsys.readouterr().err


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    assert VERSION in capsys.readouterr().out


def test_pyproject_declare_le_paquet_la_commande_et_les_extras():
    donnees = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))
    projet = donnees["project"]

    assert projet["name"] == "predimaint"
    assert projet["scripts"]["predimaint-predict"] == "predimaint.cli:main"
    assert "scikit-learn" in " ".join(projet["dependencies"])
    assert {"ui", "dev"} <= set(projet["optional-dependencies"])

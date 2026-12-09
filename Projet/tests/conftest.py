"""Fixtures partagees par les tests.

La cle API est posee des l'import, avant que l'application ne soit importee
par un test : sinon `verify_api_key` repondrait 500 au lieu de tester le 401.
"""

from __future__ import annotations

import os

os.environ.setdefault("PREDIMAINT_API_KEY", "cle-de-test")

import pytest  # noqa: E402

from predimaint.data import make_synthetic  # noqa: E402
from predimaint.train import train_model  # noqa: E402


@pytest.fixture(scope="session")
def model_dir(tmp_path_factory):
    """Entraine une petite foret sur le jeu synthetique, une fois pour la session."""
    dossier = tmp_path_factory.mktemp("modele")
    df = make_synthetic(n=1_500, seed=11)
    train_model(df, model_dir=dossier, n_estimators=60, log_mlflow=False)
    return dossier


@pytest.fixture(scope="session")
def modele_path(model_dir):
    return model_dir / "model.joblib"

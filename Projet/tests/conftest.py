"""Fixtures partagees par les tests.

La cle API est posee des l'import, avant que l'application ne soit importee
par un test : sinon `require_api_key` repondrait 500 au lieu de tester le 401.
Le LLM local est desactive par defaut : les tests sont hors ligne et les
routes qui en ont besoin remplacent la dependance par un faux LLM.
"""

from __future__ import annotations

import os

# Valeurs posees avant l'import de l'application : les tests sont ainsi
# deterministes meme si le poste a exporte d'autres variables (une cle
# differente ferait echouer les tests 401, un LLM actif ferait partir de vrais
# appels reseau).
os.environ["PREDIMAINT_API_KEY"] = "cle-de-test"
os.environ["PREDIMAINT_ADMIN_KEY"] = "cle-admin-test"
os.environ["PREDIMAINT_LLM_ENABLED"] = "0"
os.environ["PREDIMAINT_RATE_LIMIT"] = "60"
# Les tests de cles par utilisateur posent leur propre valeur ; on repart
# d'une base propre meme si le poste en exporte une.
os.environ.pop("PREDIMAINT_API_KEYS", None)

import pytest  # noqa: E402

from predimaint.data import make_synthetic  # noqa: E402
from predimaint.ratelimit import limiteur  # noqa: E402
from predimaint.train import train_model  # noqa: E402


@pytest.fixture(autouse=True)
def compteurs_de_debit_remis_a_zero():
    """Chaque test demarre avec un quota vierge (limiteur en memoire partage)."""
    limiteur.reset()
    yield
    limiteur.reset()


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

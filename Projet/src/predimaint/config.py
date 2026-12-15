"""Configuration du service, lue dans l'environnement.

Aucune valeur sensible n'est ecrite dans le code : la cle API vient de
`PREDIMAINT_API_KEY`. Si elle manque, l'API refuse de demarrer et le dit
clairement, plutot que de tourner avec une cle par defaut.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

VERSION = "0.1.0"

# Racine du projet (le dossier qui contient src/, models/, ui/...).
RACINE = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    """Parametres figes au demarrage."""

    api_key: str | None
    model_path: Path
    docs_dir: Path
    log_level: str = "INFO"
    version: str = VERSION


def get_settings() -> Settings:
    """Lit l'environnement a chaque appel.

    On ne memorise pas le resultat : les tests peuvent changer les variables
    entre deux appels sans redemarrer le processus.
    """
    docs_dir = Path(os.getenv("PREDIMAINT_DOCS_DIR") or "docs/fiches")
    if not docs_dir.is_absolute():
        # Un chemin relatif se lit depuis la racine du projet, pas depuis le
        # dossier courant : l'API fonctionne ainsi lancée de n'importe où.
        docs_dir = RACINE / docs_dir

    return Settings(
        api_key=os.getenv("PREDIMAINT_API_KEY") or None,
        model_path=Path(
            os.getenv("PREDIMAINT_MODEL_PATH", str(RACINE / "models" / "model.joblib"))
        ),
        docs_dir=docs_dir,
        log_level=os.getenv("PREDIMAINT_LOG_LEVEL", "INFO").upper(),
    )

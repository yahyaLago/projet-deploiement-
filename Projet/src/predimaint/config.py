"""Configuration du service, lue dans l'environnement.

Aucune valeur sensible n'est ecrite dans le code : les cles API viennent de
`PREDIMAINT_API_KEY` (technicien) et `PREDIMAINT_ADMIN_KEY` (administrateur).
Si la cle technicien manque, l'API refuse les routes protegees et le dit
clairement, plutot que de tourner avec une cle par defaut.

Le LLM local (Ollama) est optionnel : s'il n'est pas joignable ou s'il est
desactive (`PREDIMAINT_LLM_ENABLED=0`), l'assistant revient a une reponse
extractive TF-IDF, sans appel reseau.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

VERSION = "0.2.0"

# Racine du projet (le dossier qui contient src/, models/, ui/...).
# En developpement, le module est dans <projet>/src/predimaint : on remonte de
# deux niveaux. Dans un wheel installe (site-packages), ce dossier n'a pas de
# pyproject.toml : on prend le dossier courant, pour que la commande
# `predimaint-predict` trouve models/model.joblib la ou l'utilisateur se place.
_SOURCE = Path(__file__).resolve().parents[2]
RACINE = _SOURCE if (_SOURCE / "pyproject.toml").exists() else Path.cwd()

# Origines autorisees par defaut pour le client web statique (TP2) :
# `python -m http.server 5500 --directory web`.
ORIGINES_PAR_DEFAUT = "http://localhost:5500,http://127.0.0.1:5500"


@dataclass(frozen=True)
class Settings:
    """Parametres figes au demarrage."""

    api_key: str | None
    admin_key: str | None
    model_path: Path
    docs_dir: Path
    data_path: Path
    index_dir: Path
    logs_dir: Path
    cors_origins: tuple[str, ...] = ()
    llm_enabled: bool = True
    llm_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:1.5b"
    embed_model: str = "qwen3-embedding:0.6b"
    log_level: str = "INFO"
    version: str = VERSION

    @property
    def predictions_log(self) -> Path:
        """Journal des predictions : matiere premiere de la detection de derive."""
        return self.logs_dir / "predictions.jsonl"


def _liste(variable: str, defaut: str) -> tuple[str, ...]:
    """Transforme une liste separee par des virgules en tuple propre."""
    return tuple(
        element.strip()
        for element in os.getenv(variable, defaut).split(",")
        if element.strip()
    )


def _booleen(variable: str, defaut: bool = True) -> bool:
    """Lit un booleen d'environnement (1/true/oui contre 0/false/non)."""
    brut = os.getenv(variable)
    if brut is None:
        return defaut
    return brut.strip().lower() not in {"0", "false", "non", "no", "off", ""}


def get_settings() -> Settings:
    """Lit l'environnement a chaque appel.

    On ne memorise pas le resultat : les tests peuvent changer les variables
    entre deux appels sans redemarrer le processus.
    """
    docs_dir = Path(os.getenv("PREDIMAINT_DOCS_DIR") or "docs/fiches")
    if not docs_dir.is_absolute():
        # Un chemin relatif se lit depuis la racine du projet, pas depuis le
        # dossier courant : l'API fonctionne ainsi lancee de n'importe ou.
        docs_dir = RACINE / docs_dir

    return Settings(
        api_key=os.getenv("PREDIMAINT_API_KEY") or None,
        admin_key=os.getenv("PREDIMAINT_ADMIN_KEY") or None,
        model_path=Path(
            os.getenv("PREDIMAINT_MODEL_PATH", str(RACINE / "models" / "model.joblib"))
        ),
        docs_dir=docs_dir,
        data_path=Path(
            os.getenv(
                "PREDIMAINT_DATA_PATH",
                str(RACINE / "data" / "raw" / "ai4i2020.csv"),
            )
        ),
        index_dir=Path(os.getenv("PREDIMAINT_INDEX_DIR", str(RACINE / "index"))),
        logs_dir=Path(os.getenv("PREDIMAINT_LOGS_DIR", str(RACINE / "logs"))),
        cors_origins=_liste("PREDIMAINT_CORS_ORIGINS", ORIGINES_PAR_DEFAUT),
        llm_enabled=_booleen("PREDIMAINT_LLM_ENABLED", True),
        llm_url=os.getenv("PREDIMAINT_LLM_URL", "http://localhost:11434"),
        llm_model=os.getenv("PREDIMAINT_LLM_MODEL", "qwen2.5:1.5b"),
        embed_model=os.getenv("PREDIMAINT_EMBED_MODEL", "qwen3-embedding:0.6b"),
        log_level=os.getenv("PREDIMAINT_LOG_LEVEL", "INFO").upper(),
    )

"""Configuration du TP8 : serveur Ollama, modèles et chemins du corpus.

Comme au TP7, rien n'est figé dans le code : `get_settings()` relit
l'environnement à chaque appel pour que les tests et les mesures puissent
changer d'URL, de modèle ou de dossier sans redémarrer Python.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Racine du TP8 (le dossier qui contient maintai/, corpus/, rag_eval/).
ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    """Paramètres du TP8, lus dans l'environnement."""

    llm_url: str
    llm_model: str
    embed_model: str
    corpus_dir: Path
    index_dir: Path
    eval_dir: Path


def get_settings() -> Settings:
    """Lit l'environnement au moment de l'appel, jamais mis en cache."""
    return Settings(
        llm_url=os.getenv("MAINTAI_LLM_URL", "http://localhost:11434").rstrip("/"),
        llm_model=os.getenv("MAINTAI_LLM_MODEL", "qwen2.5:1.5b"),
        embed_model=os.getenv("MAINTAI_EMBED_MODEL", "qwen3-embedding:0.6b"),
        corpus_dir=Path(os.getenv("MAINTAI_CORPUS_DIR", str(ROOT / "corpus"))),
        index_dir=Path(os.getenv("MAINTAI_INDEX_DIR", str(ROOT / "index"))),
        eval_dir=Path(os.getenv("MAINTAI_EVAL_DIR", str(ROOT / "rag_eval"))),
    )

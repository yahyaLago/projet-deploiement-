"""Securite : verification de la cle API.

`secrets.compare_digest` evite qu'une comparaison naive laisse fuiter la
longueur du secret par le temps de reponse. Si aucune cle n'est configuree,
on renvoie 500 : c'est une erreur de deploiement, pas un acces refuse.
"""

from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, status

from .config import get_settings


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Dependance FastAPI : leve 401 si la cle est absente ou fausse."""
    settings = get_settings()

    if not settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Cle API non configuree : definissez PREDIMAINT_API_KEY.",
        )

    if x_api_key is None or not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cle API absente ou invalide (en-tete X-API-Key).",
            headers={"WWW-Authenticate": "ApiKey"},
        )

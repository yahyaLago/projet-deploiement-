"""Securite : authentification par cle API et roles (technicien, admin).

Deux cles sont lues dans l'environnement, jamais dans le code :
- `PREDIMAINT_API_KEY` : cle technicien (predire, interroger l'assistant) ;
- `PREDIMAINT_ADMIN_KEY` : cle administrateur (en plus des droits technicien :
  reindexer le corpus, consulter les fiches reservees).

`secrets.compare_digest` evite qu'une comparaison naive laisse fuiter la
longueur du secret par le temps de reponse. Si la cle technicien n'est pas
configuree, on renvoie 500 : c'est une erreur de deploiement, pas un acces
refuse. Une cle valide mais sans le role admin recoit 403 sur les routes
reservees (TP9).
"""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from .config import get_settings


def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> str:
    """Dependance FastAPI : renvoie le role (« technicien » ou « admin »).

    Leve 401 si la cle est absente ou fausse, 500 si le serveur n'a pas de
    cle technicien configuree. La cle admin est testee d'abord : elle est
    aussi une cle valide pour les routes technicien.
    """
    settings = get_settings()

    if not settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Cle API non configuree : definissez PREDIMAINT_API_KEY.",
        )

    if (
        x_api_key is not None
        and settings.admin_key
        and secrets.compare_digest(x_api_key, settings.admin_key)
    ):
        return "admin"

    if x_api_key is not None and secrets.compare_digest(x_api_key, settings.api_key):
        return "technicien"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Cle API absente ou invalide (en-tete X-API-Key).",
        headers={"WWW-Authenticate": "ApiKey"},
    )


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Variante historique : verifie la cle sans exposer le role."""
    require_api_key(x_api_key)


def require_admin(role: Annotated[str, Depends(require_api_key)]) -> str:
    """Une cle valide ne suffit pas : il faut le role admin (403 sinon)."""
    if role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation reservee a l'administrateur (cle admin requise).",
        )
    return role

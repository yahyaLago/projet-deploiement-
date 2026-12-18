"""Securite : cles par utilisateur, roles (technicien, admin) et debit.

Les cles sont lues dans l'environnement, jamais dans le code :
- `PREDIMAINT_API_KEY` : cle technicien historique ;
- `PREDIMAINT_ADMIN_KEY` : cle administrateur historique (reindexer le corpus,
  consulter les fiches reservees) ;
- `PREDIMAINT_API_KEYS` : cles par utilisateur au format `nom:role:cle,...`,
  pour identifier qui appelle l'API (journal, quota) au-dela du role.

`secrets.compare_digest` evite qu'une comparaison naive laisse fuiter la
longueur du secret par le temps de reponse. Si aucune cle n'est configuree, on
renvoie 500 : c'est une erreur de deploiement, pas un acces refuse. Une cle
valide mais sans le role admin recoit 403 sur les routes reservees (TP9).

Chaque requete authentifiee consomme une unite du quota de son utilisateur
(`PREDIMAINT_RATE_LIMIT`, requetes par minute) ; au-dela, reponse 429 avec
l'en-tete `Retry-After`.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from .config import CleApi, get_settings
from .ratelimit import LimiteAtteinte, limiteur


@dataclass(frozen=True)
class Utilisateur:
    """Identite associee a une cle API valide."""

    nom: str
    role: str


def _authentifier(x_api_key: str | None) -> Utilisateur:
    """Verifie la cle et renvoie l'utilisateur (nom + role), sans compter la requete."""
    settings = get_settings()

    if not settings.api_keys:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Aucune cle API configuree : definissez PREDIMAINT_API_KEY "
                "ou PREDIMAINT_API_KEYS."
            ),
        )

    if x_api_key is not None:
        trouve: CleApi | None = None
        for entree in settings.api_keys:
            # On compare toutes les cles (pas de sortie anticipee sur la
            # premiere correspondance) : le temps de reponse ne revele pas
            # la position de la cle dans la liste.
            if secrets.compare_digest(x_api_key, entree.cle):
                trouve = entree
        if trouve is not None:
            return Utilisateur(nom=trouve.nom, role=trouve.role)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Cle API absente ou invalide (en-tete X-API-Key).",
        headers={"WWW-Authenticate": "ApiKey"},
    )


def _verifier_debit(request: Request, utilisateur: Utilisateur) -> None:
    """Applique le quota de l'utilisateur et note son nom pour le journal."""
    settings = get_settings()
    try:
        limiteur.verifier(utilisateur.nom, settings.rate_limit)
    except LimiteAtteinte as erreur:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Limite de {erreur.limite} requetes par minute atteinte pour "
                f"{utilisateur.nom}. Reessayez dans {erreur.retry_after} s."
            ),
            headers={"Retry-After": str(erreur.retry_after)},
        ) from erreur
    request.state.utilisateur = utilisateur.nom


def utilisateur_courant(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> Utilisateur:
    """Dependance FastAPI : authentifie la cle puis verifie le quota."""
    utilisateur = _authentifier(x_api_key)
    _verifier_debit(request, utilisateur)
    return utilisateur


def require_api_key(
    user: Annotated[Utilisateur, Depends(utilisateur_courant)],
) -> str:
    """Dependance FastAPI : renvoie le role (technicien ou admin).

    Leve 401 si la cle est absente ou fausse, 429 si le quota est depasse,
    500 si le serveur n'a aucune cle configuree.
    """
    return user.role


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Variante historique : verifie la cle sans exposer le role."""
    _authentifier(x_api_key)


def require_admin(
    user: Annotated[Utilisateur, Depends(utilisateur_courant)],
) -> str:
    """Une cle valide ne suffit pas : il faut le role admin (403 sinon)."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation reservee a l'administrateur (cle admin requise).",
        )
    return user.role

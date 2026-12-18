"""Tests unitaires du limiteur de debit (sans HTTP)."""

from __future__ import annotations

import pytest

from predimaint.ratelimit import LimiteAtteinte, RateLimiter


def _horloge_fixe() -> tuple[list[float], RateLimiter]:
    temps = [100.0]
    return temps, RateLimiter(horloge=lambda: temps[0])


def test_le_limiteur_bloque_apres_le_quota_avec_retry_after():
    temps, limiteur = _horloge_fixe()
    limiteur.verifier("alice", 2)
    limiteur.verifier("alice", 2)

    with pytest.raises(LimiteAtteinte) as exc_info:
        limiteur.verifier("alice", 2)
    erreur = exc_info.value
    assert erreur.utilisateur == "alice"
    assert erreur.limite == 2
    assert erreur.retry_after == 60


def test_le_quota_est_independant_par_utilisateur():
    _, limiteur = _horloge_fixe()
    limiteur.verifier("alice", 1)
    with pytest.raises(LimiteAtteinte):
        limiteur.verifier("alice", 1)
    # Bob a sa propre cle et son propre quota.
    limiteur.verifier("bob", 1)


def test_la_fenetre_se_reinitialise_apres_60_secondes():
    temps, limiteur = _horloge_fixe()
    limiteur.verifier("alice", 1)

    temps[0] += 59.9
    with pytest.raises(LimiteAtteinte) as exc_info:
        limiteur.verifier("alice", 1)
    assert exc_info.value.retry_after == 1

    temps[0] += 0.2
    limiteur.verifier("alice", 1)


def test_limite_zero_desactive_la_limitation():
    _, limiteur = _horloge_fixe()
    for _ in range(200):
        limiteur.verifier("alice", 0)


def test_reset_efface_les_compteurs():
    _, limiteur = _horloge_fixe()
    limiteur.verifier("alice", 1)
    with pytest.raises(LimiteAtteinte):
        limiteur.verifier("alice", 1)
    limiteur.reset()
    limiteur.verifier("alice", 1)

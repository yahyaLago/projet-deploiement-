"""Surveillance de l'API : journal des requetes, compteurs et journal des predictions.

Trois niveaux, du plus grossier au plus fin (TP7) :

1. le service repond-il ?                 -> GET /health
2. les requetes se passent-elles ?        -> journal (docker logs) et GET /stats
3. le modele voit-il encore des donnees normales ? -> logs/predictions.jsonl,
   compare aux donnees d'entrainement par `python -m predimaint.drift`

Aucune cle API ni donnee personnelle n'est journalisee : seulement des mesures
physiques, le score et le niveau d'alerte.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger("predimaint")
if not logger.handlers:
    # Une ligne par requete sur la sortie standard : `docker logs` la recupere.
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class RequestStats:
    """Compteurs en memoire depuis le demarrage de l'API (remis a zero au redemarrage)."""

    def __init__(self) -> None:
        self.requests = 0
        self.errors = 0  # reponses 5xx : une panne de notre cote
        self.total_ms = 0.0
        self.max_ms = 0.0  # la plus lente depuis le demarrage
        self.by_status: dict[int, int] = {}

    def record(self, status_code: int, ms: float) -> None:
        self.requests += 1
        self.total_ms += ms
        self.max_ms = max(self.max_ms, ms)
        self.by_status[status_code] = self.by_status.get(status_code, 0) + 1
        if status_code >= 500:
            self.errors += 1

    def summary(self) -> dict:
        return {
            "requests": self.requests,
            "errors": self.errors,
            # La moyenne lisse les pics : le maximum les montre, sans historique.
            "mean_latency_ms": round(self.total_ms / self.requests, 1)
            if self.requests
            else 0.0,
            "max_latency_ms": round(self.max_ms, 1),
            "by_status": {str(code): n for code, n in sorted(self.by_status.items())},
        }


def log_prediction(path: Path, reading: dict, result: dict) -> None:
    """Ajoute une ligne JSON par prediction : l'entree recue et la reponse du modele."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ligne = {
        "time": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **reading,
        "failure_probability": result["failure_probability"],
        "alert_level": result["alert_level"],
        "prediction": result["prediction"],
        "likely_mode": result["likely_mode"],
    }
    with path.open("a", encoding="utf-8") as fichier:
        fichier.write(json.dumps(ligne, ensure_ascii=False) + "\n")

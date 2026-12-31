"""Test de charge simple de l'API : requetes sequentielles et latence p95.

Il ne remplace pas un outil de charge professionnel (Locust, k6) : il verifie
le critere du cahier des charges — 100 requetes sequentielles, 100 % de HTTP
200 et un p95 sous 150 ms — avec un seul client, comme le ferait un poste de
maintenance qui interroge l'API cycle par cycle.

Usage :
    python scripts/load_test.py --url http://localhost:8000 --api-key technician321
    set PREDIMAINT_API_KEY=technician321 && python scripts/load_test.py

Attention : l'API limite par defaut les requetes par utilisateur
(PREDIMAINT_RATE_LIMIT=60/min). Pour un test de charge sequentiel, demarrer
l'API avec PREDIMAINT_RATE_LIMIT=0 (illimite), sinon les requetes au-dela du
quota recoivent 429.

Code de sortie : 0 si les criteres sont tenus, 1 sinon, 2 si configuration
incomplete (cle absente, API injoignable).
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time

import httpx

# Releve realiste et stable (type M, temperatures et couple nominaux).
RELEVE = {
    "product_type": "M",
    "air_temperature_k": 298.1,
    "process_temperature_k": 308.6,
    "rotational_speed_rpm": 1_551,
    "torque_nm": 42.8,
    "tool_wear_min": 120,
}


def percentile(valeurs: list[float], p: float) -> float:
    """Percentile par rang le plus proche (pas d'interpolation, suffisant ici)."""
    triees = sorted(valeurs)
    rang = max(1, math.ceil(p / 100 * len(triees)))
    return triees[rang - 1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Test de charge sequentiel de /predict.")
    parser.add_argument("--url", default="http://localhost:8000", help="URL de base de l'API")
    parser.add_argument(
        "--api-key",
        default=os.getenv("PREDIMAINT_API_KEY", ""),
        help="cle X-API-Key (par defaut la variable PREDIMAINT_API_KEY)",
    )
    parser.add_argument("--requests", type=int, default=100, help="nombre de requetes mesurees")
    parser.add_argument(
        "--warmup", type=int, default=5, help="requetes non comptees avant la mesure"
    )
    parser.add_argument("--p95-max-ms", type=float, default=150.0, help="seuil p95 a respecter")
    args = parser.parse_args()

    if not args.api_key:
        print(
            "Cle API absente : passez --api-key ou definissez PREDIMAINT_API_KEY.",
            file=sys.stderr,
        )
        return 2
    if args.requests < 1:
        print("--requests doit etre au moins 1.", file=sys.stderr)
        return 2

    entetes = {"X-API-Key": args.api_key}
    base = args.url.rstrip("/")
    durees: list[float] = []
    codes: dict[int, int] = {}

    try:
        with httpx.Client(base_url=base, headers=entetes, timeout=10.0) as client:
            sante = client.get("/health")
            sante.raise_for_status()
            if not sante.json().get("model_loaded", False):
                print(
                    "Le modele n'est pas charge sur l'API (/health -> model_loaded=false). "
                    "Lancez l'entrainement puis redemarrez l'API.",
                    file=sys.stderr,
                )
                return 2

            for _ in range(args.warmup):
                client.post("/predict", json=RELEVE)

            for _ in range(args.requests):
                debut = time.perf_counter()
                reponse = client.post("/predict", json=RELEVE)
                durees.append((time.perf_counter() - debut) * 1000.0)
                codes[reponse.status_code] = codes.get(reponse.status_code, 0) + 1
    except httpx.HTTPError as erreur:
        print(f"API injoignable ou reponse invalide : {erreur}", file=sys.stderr)
        return 2

    total = len(durees)
    succes = codes.get(200, 0)
    p50 = percentile(durees, 50)
    p95 = percentile(durees, 95)
    p99 = percentile(durees, 99)
    moyenne = sum(durees) / total

    print(f"Requetes mesurees : {total} (warmup {args.warmup})")
    print(f"Codes HTTP        : {dict(sorted(codes.items()))}")
    print(
        f"Latence (ms)      : moyenne {moyenne:.1f} | p50 {p50:.1f} | "
        f"p95 {p95:.1f} | p99 {p99:.1f} | max {max(durees):.1f}"
    )

    ok_http = succes == total
    ok_p95 = p95 <= args.p95_max_ms
    print(f"Criteres          : 100 % HTTP 200 {'OK' if ok_http else 'ECHEC'} | "
          f"p95 <= {args.p95_max_ms:.0f} ms {'OK' if ok_p95 else 'ECHEC'} ({p95:.1f} ms)")
    return 0 if (ok_http and ok_p95) else 1


if __name__ == "__main__":
    raise SystemExit(main())

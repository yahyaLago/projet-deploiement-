"""Client Python de l'API PrediMaint (TP3).

L'interface Streamlit et le simulateur de releves parlent a l'API par HTTP :
ce module isole les URL, l'en-tete `X-API-Key`, les delais et les erreurs pour
que le reste du code manipule des dictionnaires Python.

Deux cles, comme dans l'API (TP9) :
- `api_key` : role technicien (prediction, assistant, incident) ;
- `admin_key` : role administrateur (fiche tarifaire, `/assistant/reindex`).

Usage :
    from predimaint.client import PrediMaintClient

    api = PrediMaintClient("http://localhost:8000", api_key="ma-cle")
    print(api.predict({...}))
"""

from __future__ import annotations

from typing import Any

import httpx


class PrediMaintError(RuntimeError):
    """Erreur HTTP ou reseau renvoyee par l'API, avec son code et son detail."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        message = f"HTTP {status_code} : {detail}" if status_code else detail
        super().__init__(message)


class PrediMaintClient:
    """Client HTTP de l'API PrediMaint, sans dependance a Streamlit."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        api_key: str = "",
        admin_key: str = "",
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.admin_key = admin_key
        self.timeout = timeout
        self._http = http_client or httpx.Client(timeout=timeout)

    def _headers(self, admin: bool = False) -> dict[str, str]:
        cle = self.admin_key if admin else self.api_key
        return {"X-API-Key": cle} if cle else {}

    def _request(
        self,
        methode: str,
        chemin: str,
        *,
        admin: bool = False,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> dict:
        try:
            reponse = self._http.request(
                methode,
                f"{self.base_url}{chemin}",
                headers=self._headers(admin),
                timeout=timeout if timeout is not None else self.timeout,
                **kwargs,
            )
        except httpx.HTTPError as err:
            raise PrediMaintError(0, f"API injoignable ({self.base_url}) : {err}") from err

        if reponse.status_code >= 400:
            try:
                detail = reponse.json().get("detail", reponse.text)
            except (ValueError, AttributeError):
                detail = reponse.text
            if not isinstance(detail, str):
                detail = str(detail)
            raise PrediMaintError(reponse.status_code, detail)

        try:
            return reponse.json()
        except ValueError as err:
            raise PrediMaintError(
                reponse.status_code, f"Reponse non JSON de l'API : {err}"
            ) from err

    def health(self) -> dict:
        """Etat du service et chargement du modele."""
        return self._request("GET", "/health")

    def stats(self) -> dict:
        """Compteurs de requetes depuis le demarrage (supervision TP7)."""
        return self._request("GET", "/stats")

    def drift(self, last: int | None = None) -> dict:
        """Derive des entrees ; `last` limite la fenetre aux N derniers releves."""
        params = {"last": last} if last is not None else None
        return self._request("GET", "/drift", params=params)

    def model(self) -> dict:
        """Metadonnees du modele charge (seuil, metriques, version)."""
        return self._request("GET", "/model")

    def dataset_summary(self) -> dict:
        """Apercu du jeu de donnees AI4I (onglet Donnees)."""
        return self._request("GET", "/dataset/summary")

    def predict(self, reading: dict) -> dict:
        """Score de panne d'un releve de capteurs."""
        return self._request("POST", "/predict", json=reading)

    def explain(self, reading: dict) -> dict:
        """Importance globale et effet local des variables pour un releve (TP10)."""
        return self._request("POST", "/explain", json=reading)

    def assistant(
        self,
        question: str,
        *,
        failure_mode: str | None = None,
        use_llm: bool | None = None,
        admin: bool = False,
        timeout: float = 300.0,
    ) -> dict:
        """Question a l'assistant documentaire, avec le role choisi.

        `use_llm=None` laisse la valeur par defaut de l'API (`true`) ; le mode
        semantique et le LLM restent optionnels cote serveur.
        """
        charge: dict[str, Any] = {"question": question}
        if failure_mode:
            charge["failure_mode"] = failure_mode
        if use_llm is not None:
            charge["use_llm"] = use_llm
        return self._request(
            "POST", "/assistant", admin=admin, json=charge, timeout=timeout
        )

    def incident(self, message: str, *, timeout: float = 300.0) -> dict:
        """Transforme un message libre en incident structure (LLM local)."""
        return self._request(
            "POST", "/incident", json={"message": message}, timeout=timeout
        )

    def reindex(self, *, timeout: float = 300.0) -> dict:
        """Reconstruit l'index documentaire ; cle admin obligatoire (403 sinon)."""
        return self._request(
            "POST", "/assistant/reindex", admin=True, timeout=timeout
        )

    def close(self) -> None:
        """Ferme le client HTTP sous-jacent."""
        self._http.close()

    def __enter__(self) -> PrediMaintClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

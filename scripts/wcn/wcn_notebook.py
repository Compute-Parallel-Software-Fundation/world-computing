"""Local notebook client; this is not an installed PyPI package."""

import json
import math
import os
import re
import time
from collections.abc import Callable
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit


class WCNError(RuntimeError):
    pass


class WCNClient:
    def __init__(self, portal_url: str | None = None):
        if portal_url is None:
            folder = (
                Path(os.environ["LOCALAPPDATA"]) / "WorldComputingNetwork"
                if os.name == "nt"
                else Path.home() / ".local/share/wcn"
            )
            portal_url = (folder / "notebook" / "portal.url").read_text("ascii").strip()
        url = urlsplit(portal_url)
        if (
            url.scheme != "http"
            or url.hostname != "127.0.0.1"
            or not url.port
            or url.username is not None
            or url.password is not None
            or url.query
            or url.path not in ("", "/")
            or not re.fullmatch("[0-9a-f]{64}", url.fragment)
        ):
            raise ValueError(
                "URL du portail local avec clé de session requise ; connexions distantes interdites."
            )
        self.port = url.port
        self.origin = f"http://127.0.0.1:{self.port}"
        self._key = url.fragment
        self.capabilities = self._post("/science/capabilities", {})

    def _post(self, route: str, payload: dict) -> dict:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            connection.request(
                "POST",
                route,
                json.dumps(payload).encode("utf-8"),
                {
                    "Origin": self.origin,
                    "X-WCN": self._key,
                    "Content-Type": "application/json",
                },
            )
            response = connection.getresponse()
            raw = response.read()
            if response.status == 403:
                raise WCNError(
                    "Session expirée ; relancez le portail et recréez le client."
                )
            try:
                result = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise WCNError("Réponse du portail non JSON.") from exc
            if not isinstance(result, dict):
                raise WCNError("Réponse du portail incorrecte.")
            if response.status != 200:
                message = result.get("error", f"HTTP {response.status}")
                if route == "/science/capabilities":
                    message = "API scientifique absente : démarrez l'agent expérimental notebook_portal.py, pas le portail 2.8.0."
                raise WCNError(message)
            return result
        finally:
            connection.close()

    def prepare(self, samples: int, seed: int = 2026) -> dict:
        return self._post("/science/prepare", {"samples": samples, "seed": seed})

    def start(self, identifier: str, *, consent: bool = False) -> dict:
        return self._post("/science/start", {"id": identifier, "consent": consent})

    def status(self, identifier: str) -> dict:
        return self._post("/science/status", {"id": identifier})

    def cancel(self, identifier: str) -> dict:
        return self._post("/science/cancel", {"id": identifier})

    def wait(
        self,
        identifier: str,
        *,
        timeout: float = 120,
        poll_interval: float = 0.2,
        on_progress: Callable[[dict], None] | None = None,
    ) -> dict:
        if (
            not math.isfinite(timeout)
            or timeout <= 0
            or not math.isfinite(poll_interval)
            or not 0 < poll_interval <= 5
        ):
            raise ValueError(
                "Délai positif fini et intervalle de suivi entre 0 et 5 secondes requis."
            )
        deadline = time.monotonic() + timeout
        while True:
            status = self.status(identifier)
            if on_progress:
                on_progress(status)
            if status["state"] == "failed":
                raise WCNError(status["error"])
            if status["state"] in ("completed", "cancelled", "interrupted"):
                return status
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    "Suivi expiré ; la tâche peut continuer. Utilisez cancel(id) pour l'arrêter."
                )
            time.sleep(min(poll_interval, max(0, deadline - time.monotonic())))

    def result(self, identifier: str, *, allow_partial: bool = False) -> dict:
        return self._post(
            "/science/result", {"id": identifier, "allow_partial": allow_partial}
        )

    def export(
        self, identifier: str, format: str = "json", *, allow_partial: bool = False
    ) -> dict:
        return self._post(
            "/science/export",
            {"id": identifier, "format": format, "allow_partial": allow_partial},
        )

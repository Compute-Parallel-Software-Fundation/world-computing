"""Accès à usage unique, uniquement dans le lanceur de bureau local."""

import logging
import secrets
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware


def enable_desktop(app: FastAPI, root: Path, port: int) -> None:
    from main import admin, operator

    origin = f"http://127.0.0.1:{port}"
    code: str | None = None
    deadline = 0.0
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.post(
        "/api/v1/desktop/open",
        dependencies=[Depends(operator)],
        include_in_schema=False,
    )
    async def issue(response: Response) -> str:
        nonlocal code, deadline
        code = secrets.token_urlsafe(32)
        deadline = time.monotonic() + 60
        response.headers["Cache-Control"] = "no-store"
        return code

    @app.post("/api/v1/desktop/session", include_in_schema=False)
    async def redeem(request: Request, response: Response) -> str:
        nonlocal code
        if (
            request.headers.get("origin") != origin
            or not code
            or time.monotonic() >= deadline
            or not secrets.compare_digest(
                request.headers.get("x-ocn-code", "").encode(), code.encode()
            )
        ):
            raise HTTPException(401, "Code expiré ou invalide")
        code = None
        response.headers["Cache-Control"] = "no-store"
        logging.getLogger("uvicorn.error").info(
            "Connexion locale au tableau de bord acceptée."
        )
        return admin

    app.mount("/", StaticFiles(directory=root, html=True), name="tableau-de-bord")

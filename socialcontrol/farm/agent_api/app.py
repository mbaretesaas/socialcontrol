"""FastAPI app para control local y remoto de la granja de dispositivos.

Acceso remoto recomendado: Tailscale (VPN cifrada ya instalada en este PC) → http://<IP-tailscale>:8765/
No expongas el puerto directamente a internet con port-forwarding del router.
"""
from __future__ import annotations

import os
from typing import Optional

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from socialcontrol.farm.adb_client import ADBClient
from socialcontrol.farm.farm_manager import FarmManager
from socialcontrol.farm.agent_api.routes.devices import router as devices_router
from socialcontrol.core.env import env_flag
from socialcontrol.farm.agent_api.security import (FailedAuthLimiter, NetworkAllowList, check_api_key,
                                  load_or_create_api_key)

logger = structlog.get_logger(__name__)
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
PUBLIC_PATHS = {"/", "/health", "/favicon.ico"}


def create_app(adb_client: Optional[ADBClient] = None, api_key: Optional[str] = None,
               allow_any_network: Optional[bool] = None) -> FastAPI:
    app = FastAPI(title="socialcontrol — Farm Agent", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)
    adb = adb_client or ADBClient()
    app.state.adb = adb
    app.state.farm = FarmManager(adb)
    app.state.screen_sizes = {}
    app.state.api_key = api_key or load_or_create_api_key()
    if allow_any_network is None:
        allow_any_network = env_flag("SC_FARM_ALLOW_ANY")
    app.state.allowlist = NetworkAllowList(allow_any=allow_any_network)
    app.state.limiter = FailedAuthLimiter()

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        client_ip = request.client.host if request.client else ""
        if not app.state.allowlist.is_allowed(client_ip):
            logger.warning("remote_api_network_denied", ip=client_ip, path=request.url.path)
            return JSONResponse({"detail": "red no permitida"}, status_code=403)
        if request.url.path not in PUBLIC_PATHS:
            if app.state.limiter.is_blocked(client_ip):
                return JSONResponse({"detail": "demasiados intentos fallidos; espera unos minutos"}, status_code=429)
            if not check_api_key(request.headers.get("X-API-Key"), app.state.api_key):
                app.state.limiter.record_failure(client_ip)
                return JSONResponse({"detail": "API key inválida o ausente"}, status_code=401)
            app.state.limiter.record_success(client_ip)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/")
    async def dashboard():
        return FileResponse(os.path.join(STATIC_DIR, "dashboard.html"), headers={"Cache-Control": "no-store"})

    app.include_router(devices_router)
    return app

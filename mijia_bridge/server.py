"""FastAPI application factory."""

from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
from typing import Any, Callable, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from vendor.mijiaAPI.errors import (
    APIError,
    DeviceActionError,
    DeviceGetError,
    DeviceNotFoundError,
    DeviceSetError,
    GetDeviceInfoError,
    LoginError,
    MultipleDevicesFoundError,
)

from . import __version__
from .auth import LoginManager
from .bridge import DeviceNotFound, MijiaBridge, NotAuthenticated, SpecNotFound
from .config import ServerConfig
from .routes import auth_routes, devices, raw, scenes, system

PUBLIC_PATHS = {"/", "/api/v1/health", "/health", "/docs", "/redoc", "/openapi.json"}


def create_app(
    config: ServerConfig,
    shutdown_hook: Optional[Callable[[], None]] = None,
) -> FastAPI:
    bridge = MijiaBridge(config)
    bridge.login_manager = LoginManager(bridge)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        # Nothing to close: requests.Session is short-lived per operation.

    app = FastAPI(
        title="MijiaApiApp",
        description=(
            "跨平台米家设备 HTTP API 服务。安装后在 Windows / Linux / macOS / "
            "Android 上以相同接口供其他应用调用。完整文档见 /docs。"
        ),
        version=__version__,
        lifespan=lifespan,
    )
    app.state.bridge = bridge
    app.state.config = config
    app.state.shutdown_hook = shutdown_hook

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def api_key_guard(request: Request, call_next):
        if config.api_key and request.url.path not in PUBLIC_PATHS:
            supplied = request.headers.get("X-API-Key") or request.query_params.get(
                "api_key"
            )
            if not supplied or not hmac.compare_digest(supplied, config.api_key):
                return JSONResponse(
                    status_code=401,
                    content={
                        "ok": False,
                        "error": {"code": "INVALID_API_KEY", "message": "API Key 无效或缺失"},
                    },
                )
        return await call_next(request)

    prefix = "/api/v1"
    app.include_router(system.router, prefix=prefix)
    app.include_router(auth_routes.router, prefix=prefix)
    app.include_router(devices.misc_router, prefix=prefix)
    app.include_router(devices.router, prefix=prefix)
    app.include_router(scenes.misc_router, prefix=prefix)
    app.include_router(scenes.router, prefix=prefix)
    app.include_router(raw.router, prefix=prefix)

    def error(code: str, message: str, status: int) -> JSONResponse:
        return JSONResponse(
            status_code=status,
            content={"ok": False, "error": {"code": code, "message": message}},
        )

    @app.exception_handler(NotAuthenticated)
    async def not_authenticated(request: Request, exc: NotAuthenticated):
        return error("NOT_AUTHENTICATED", str(exc), 401)

    @app.exception_handler(DeviceNotFound)
    @app.exception_handler(DeviceNotFoundError)
    @app.exception_handler(MultipleDevicesFoundError)
    @app.exception_handler(SpecNotFound)
    async def not_found(request: Request, exc: Exception):
        return error("NOT_FOUND", str(exc), 404)

    @app.exception_handler(GetDeviceInfoError)
    @app.exception_handler(LoginError)
    @app.exception_handler(APIError)
    @app.exception_handler(DeviceGetError)
    @app.exception_handler(DeviceSetError)
    @app.exception_handler(DeviceActionError)
    async def upstream_error(request: Request, exc: Exception):
        return error("UPSTREAM_ERROR", str(exc), 502)

    @app.exception_handler(ValueError)
    async def bad_request(request: Request, exc: ValueError):
        return error("BAD_REQUEST", str(exc), 400)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        response = await http_exception_handler(request, exc)
        # Normalize framework errors into the same envelope.
        import json

        try:
            payload = json.loads(response.body)
            detail = payload.get("detail")
        except Exception:
            detail = exc.detail
        return error("HTTP_ERROR", str(detail), exc.status_code)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        return error("INTERNAL_ERROR", str(exc), 500)

    return app

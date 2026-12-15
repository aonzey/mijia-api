"""Service health and metadata endpoints."""

from __future__ import annotations

import hmac
import platform
import sys
import time
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse

from .. import __version__
from ..config import platform_name
from . import ok

router = APIRouter(tags=["system"])


@router.get("/health", summary="服务健康检查（无需认证）")
def health(request: Request) -> dict[str, Any]:
    bridge = request.app.state.bridge
    return ok(
        {
            "status": "ok",
            "version": __version__,
            "platform": platform_name(),
            "platform_detail": platform.platform(),
            "python": sys.version.split()[0],
            "uptime_seconds": round(time.time() - bridge.started_at, 1),
            "auth": bridge.auth_info(),
        }
    )


@router.get("/config", summary="查看当前运行配置（API Key 已隐藏）")
def get_config(request: Request) -> dict[str, Any]:
    return ok(request.app.state.config.public_dict())


def _shutdown_error(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"ok": False, "error": {"code": code, "message": message}},
    )


@router.post("/system/shutdown", summary="停止服务（必须提供 API Key）")
def shutdown(request: Request, background_tasks: BackgroundTasks) -> Any:
    """Gracefully stop the service. Requires the configured API Key.

    This endpoint deliberately requires an API Key even when the rest of the
    service is running without one, so a random LAN client cannot shut the
    Android foreground service down.
    """
    config = request.app.state.config
    supplied = request.headers.get("X-API-Key") or request.query_params.get("api_key")

    if not config.api_key:
        return _shutdown_error(
            "SHUTDOWN_API_KEY_REQUIRED",
            "尚未设置 API Key，请先在 App 界面或配置中设置后再调用 shutdown",
            401,
        )
    if not supplied or not hmac.compare_digest(supplied, config.api_key):
        return _shutdown_error(
            "INVALID_API_KEY",
            "API Key 无效或缺失，请通过 X-API-Key 请求头或 api_key 查询参数提供",
            401,
        )

    hook = getattr(request.app.state, "shutdown_hook", None)
    if hook is None:
        return _shutdown_error(
            "SHUTDOWN_UNSUPPORTED",
            "当前运行模式不支持远程停止服务",
            501,
        )

    background_tasks.add_task(hook)
    return ok({"status": "shutting_down", "message": "服务正在停止"})


@router.get("/", include_in_schema=False)
def root() -> dict[str, Any]:
    return {
        "name": "MijiaApiApp",
        "version": __version__,
        "docs": "/docs",
        "health": "/api/v1/health",
    }

"""Service health and metadata endpoints."""

from __future__ import annotations

import platform
import sys
import time
from typing import Any

from fastapi import APIRouter, Request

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


@router.get("/", include_in_schema=False)
def root() -> dict[str, Any]:
    return {
        "name": "MijiaApiApp",
        "version": __version__,
        "docs": "/docs",
        "health": "/api/v1/health",
    }

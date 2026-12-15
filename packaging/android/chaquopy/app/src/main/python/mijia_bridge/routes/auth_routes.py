"""Authentication and QR login endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from . import ok

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status", summary="查询米家认证状态")
def auth_status(request: Request) -> dict[str, Any]:
    return ok(request.app.state.bridge.auth_info())


@router.post("/login/start", summary="发起二维码登录（后台长轮询）")
def login_start(request: Request) -> dict[str, Any]:
    manager = request.app.state.bridge.login_manager
    if manager is None:
        return ok({"status": "error", "message": "登录管理器未初始化"})
    return ok(manager.start())


@router.get("/login/status", summary="轮询二维码登录结果")
def login_status(request: Request) -> dict[str, Any]:
    manager = request.app.state.bridge.login_manager
    if manager is None:
        return ok({"status": "error", "message": "登录管理器未初始化"})
    return ok(manager.status())


@router.post("/refresh", summary="主动刷新访问 Token")
def refresh(request: Request) -> dict[str, Any]:
    return ok(request.app.state.bridge.refresh_token())

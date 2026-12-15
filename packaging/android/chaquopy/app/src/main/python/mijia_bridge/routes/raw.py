"""Low-level passthrough endpoints for callers that need siid/piid/aiid."""

from __future__ import annotations

from typing import Any, Union

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from . import ok

router = APIRouter(prefix="/raw", tags=["raw"])


class RawBody(BaseModel):
    params: Union[dict, list] = Field(..., description="mijiaAPI 原始参数对象或数组")


@router.post("/props/get", summary="原始读取属性 (/miotspec/prop/get)")
def props_get(request: Request, body: RawBody) -> dict[str, Any]:
    return ok(request.app.state.bridge.raw("props_get", body.params))


@router.post("/props/set", summary="原始设置属性 (/miotspec/prop/set)")
def props_set(request: Request, body: RawBody) -> dict[str, Any]:
    return ok(request.app.state.bridge.raw("props_set", body.params))


@router.post("/action", summary="原始执行动作 (/miotspec/action)")
def action(request: Request, body: RawBody) -> dict[str, Any]:
    return ok(request.app.state.bridge.raw("action", body.params))


@router.post("/statistics", summary="获取设备统计数据")
def statistics(request: Request, body: RawBody) -> dict[str, Any]:
    return ok(request.app.state.bridge.raw("statistics", body.params))

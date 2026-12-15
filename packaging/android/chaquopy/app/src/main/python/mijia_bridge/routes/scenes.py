"""Scene and consumable endpoints."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from . import ok

router = APIRouter(prefix="/scenes", tags=["scenes"])
misc_router = APIRouter(tags=["consumables"])


class RunSceneBody(BaseModel):
    scene_id_or_name: str = Field(..., description="场景 ID 或场景名称（名称须唯一）")


@router.get("", summary="列出手动场景")
def list_scenes(
    request: Request, home_id: Optional[str] = Query(default=None)
) -> dict[str, Any]:
    return ok(request.app.state.bridge.scenes(home_id))


@router.post("/run", summary="执行手动场景")
def run_scene(request: Request, body: RunSceneBody) -> dict[str, Any]:
    return ok(request.app.state.bridge.run_scene(body.scene_id_or_name))


@misc_router.get("/consumables", summary="列出耗材（滤芯/电池等）")
def consumables(
    request: Request, home_id: Optional[str] = Query(default=None)
) -> dict[str, Any]:
    return ok(request.app.state.bridge.consumables(home_id))

"""Home / device / property / action endpoints."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Body, Query, Request
from pydantic import BaseModel, Field

from . import ok

router = APIRouter(prefix="/devices", tags=["devices"])
misc_router = APIRouter(tags=["homes"])


class SetPropertyBody(BaseModel):
    value: Any = Field(..., description="属性值；布尔/数值/字符串按设备规格校验")


class RunActionBody(BaseModel):
    value: Optional[list] = Field(default=None, description="动作参数列表")
    inputs: Optional[list] = Field(
        default=None, description="MIoT 'in' 参数（小爱音箱指令使用）"
    )
    extra: Optional[dict[str, Any]] = Field(default=None, description="其他原始参数")


class SpeakerCommandBody(BaseModel):
    prompt: str = Field(..., description="自然语言指令，例如 '打开卧室台灯'")
    quiet: bool = Field(default=True, description="是否静默执行")


class SpeakerPlayBody(BaseModel):
    text: str = Field(..., description="要朗读的文本（支持长文本，自动分块）")
    split: bool = Field(default=True, description="是否自动分块长文本")
    max_chars: Optional[int] = Field(default=None, description="每块最大字数（默认取服务端配置）")
    gap_sec: Optional[float] = Field(default=None, description="块间额外停顿秒数")


@misc_router.get("/homes", summary="列出家庭与房间")
def list_homes(request: Request) -> dict[str, Any]:
    return ok(request.app.state.bridge.homes())


@router.get("", summary="列出所有设备（含共享设备）")
def list_devices(
    request: Request,
    home_id: Optional[str] = Query(default=None),
    include_shared: bool = Query(default=True),
    refresh: bool = Query(default=False, description="强制刷新缓存"),
) -> dict[str, Any]:
    bridge = request.app.state.bridge
    return ok(
        bridge.devices(home_id=home_id, include_shared=include_shared, force=refresh)
    )


@router.get("/{did}", summary="查看单个设备详情")
def get_device(request: Request, did: str) -> dict[str, Any]:
    return ok(request.app.state.bridge.device(did).describe())


@router.get("/{did}/spec", summary="查看设备 MIoT 规格（属性/动作定义）")
def get_device_spec(request: Request, did: str) -> dict[str, Any]:
    handle = request.app.state.bridge.device(did)
    return ok(handle.spec)


@router.get("/{did}/properties", summary="读取设备全部可读属性")
def get_properties(
    request: Request,
    did: str,
    names: Optional[str] = Query(default=None, description="逗号分隔的属性名"),
) -> dict[str, Any]:
    handle = request.app.state.bridge.device(did)
    selected = [n.strip() for n in names.split(",") if n.strip()] if names else None
    return ok(handle.get_many(selected))


@router.get("/{did}/properties/{name}", summary="读取单个设备属性")
def get_property(request: Request, did: str, name: str) -> dict[str, Any]:
    handle = request.app.state.bridge.device(did)
    return ok({"name": name, "value": handle.get(name)})


@router.put("/{did}/properties/{name}", summary="设置单个设备属性")
def set_property(
    request: Request, did: str, name: str, body: SetPropertyBody
) -> dict[str, Any]:
    handle = request.app.state.bridge.device(did)
    result = handle.set(name, body.value)
    return ok({"name": name, "value": body.value, "result": result})


@router.post("/{did}/actions/{name}", summary="执行设备动作")
def run_action(
    request: Request, did: str, name: str, body: RunActionBody = Body(default=RunActionBody())
) -> dict[str, Any]:
    handle = request.app.state.bridge.device(did)
    result = handle.action(name, value=body.value, inputs=body.inputs, extra=body.extra)
    return ok({"name": name, "result": result})


@router.post("/{did}/speaker/command", summary="通过小爱音箱执行自然语言指令")
def speaker_command(
    request: Request, did: str, body: SpeakerCommandBody
) -> dict[str, Any]:
    handle = request.app.state.bridge.device(did)
    result = handle.action(
        "execute-text-directive", inputs=[body.prompt, 1 if body.quiet else 0]
    )
    return ok({"prompt": body.prompt, "result": result})


@router.post("/{did}/speaker/play", summary="通过小爱音箱朗读文本（支持长文本自动分块）")
def speaker_play(request: Request, did: str, body: SpeakerPlayBody) -> dict[str, Any]:
    handle = request.app.state.bridge.device(did)
    cfg = request.app.state.config
    summary = handle.speak_text(
        body.text,
        max_chars=body.max_chars if body.max_chars is not None else cfg.tts_max_chars,
        max_bytes=cfg.tts_max_bytes,
        gap_sec=body.gap_sec if body.gap_sec is not None else cfg.tts_gap_sec,
        chars_per_sec=cfg.tts_chars_per_sec,
        max_chunks=cfg.tts_max_chunks,
        split_enabled=body.split,
    )
    return ok({"text": body.text, "tts": summary})

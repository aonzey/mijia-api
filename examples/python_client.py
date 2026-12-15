"""Python 调用示例：列出设备、读取属性、控制设备。"""

from __future__ import annotations

import json
import os

import requests

BASE = os.getenv("MIJIA_API_URL", "http://127.0.0.1:8787/api/v1")
HEADERS = {"Content-Type": "application/json"}
if os.getenv("MIJIA_API_KEY"):
    HEADERS["X-API-Key"] = os.environ["MIJIA_API_KEY"]


def call(method: str, path: str, **kwargs):
    response = requests.request(method, f"{BASE}{path}", headers=HEADERS, timeout=30, **kwargs)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(payload["error"])
    return payload["data"]


def main() -> None:
    print("health:", call("GET", "/health")["status"])

    devices = call("GET", "/devices")
    if not devices:
        print("尚未登录或没有设备，请先 POST /auth/login/start 扫码")
        return

    device = devices[0]
    did = device["did"]
    print(f"设备: {device['name']} ({did}) online={device.get('isOnline')}")

    print("属性:", json.dumps(call("GET", f"/devices/{did}/properties"), ensure_ascii=False))

    # 按设备实际属性名修改这里
    # call("PUT", f"/devices/{did}/properties/on", json={"value": True})
    # call("PUT", f"/devices/{did}/properties/brightness", json={"value": 60})


if __name__ == "__main__":
    main()

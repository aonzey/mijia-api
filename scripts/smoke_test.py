"""Offline integration tests: exercise the real HTTP stack with a fake device.

Run:  python scripts/smoke_test.py
No Mi account or network access is required.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mijia_bridge.bridge as bridge_module
from fastapi.testclient import TestClient

from mijia_bridge import securestore
from mijia_bridge.config import load_config
from mijia_bridge.server import create_app


FAKE_SPEC = {
    "version": 2,
    "name": "米家台灯 1S",
    "spec_type": "urn:miot-spec-v2:device:light:0000A001:yeelink-lamp4:1",
    "properties": [
        {
            "name": "on",
            "description": "开关状态",
            "type": "bool",
            "rw": "rw",
            "range": None,
            "method": {"siid": 2, "piid": 1},
        },
        {
            "name": "brightness",
            "description": "亮度",
            "type": "int",
            "rw": "rw",
            "range": [1, 100, 1],
            "method": {"siid": 2, "piid": 2},
        },
    ],
    "actions": [
        {
            "name": "toggle",
            "description": "切换开关",
            "method": {"siid": 2, "aiid": 1},
        }
    ],
}


class FakeAPI:
    available = True
    auth_data = {"userId": "12345", "expireTime": 9999999999999}

    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def get_homes_list(self):
        return [
            {
                "id": "1",
                "name": "我的家",
                "roomlist": [{"name": "客厅", "dids": ["did-1"]}],
            }
        ]

    def get_devices_list(self):
        return [
            {
                "did": "did-1",
                "name": "台灯",
                "model": "yeelink.light.lamp4",
                "spec_type": FAKE_SPEC["spec_type"],
                "isOnline": True,
                "home_id": "1",
            }
        ]

    def get_shared_devices_list(self):
        return []

    def get_devices_prop(self, data):
        self.calls.append(("get", data))
        value = True if data["piid"] == 1 else 60
        return {"code": 0, "value": value}

    def set_devices_prop(self, data):
        self.calls.append(("set", data))
        return {"code": 0}

    def run_action(self, data):
        self.calls.append(("action", data))
        return {"code": 0}

    def get_statistics(self, data):
        self.calls.append(("statistics", data))
        return [{"value": "[1.0]", "time": 1700000000}]


_TMP = Path(tempfile.mkdtemp(prefix="mijia-app-test-"))


def make_client(api_key: str | None = None, authenticated: bool = True, shutdown_hook=None):
    # Always point at an isolated, non-existent auth file: tests must never
    # read or call the developer's real Mi account.
    env = {
        "MIJIA_APP_API_KEY": api_key or "",
        "MIJIA_APP_AUTH_PATH": str(_TMP / "auth.json"),
        "MIJIA_APP_DATA_DIR": str(_TMP),
    }
    config = load_config(env=env)
    app = create_app(config, shutdown_hook=shutdown_hook)
    bridge = app.state.bridge
    fake = FakeAPI()
    if authenticated:
        bridge._api = fake
        bridge.api = lambda refresh=True: fake  # type: ignore[method-assign]
        bridge_module.get_device_info = (
            lambda spec_type, cache_path=None: FAKE_SPEC
        )
    return TestClient(app), fake


def check(label: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}" + (f" -> {detail}" if detail and not condition else ""))
    if not condition:
        raise AssertionError(label)


def main() -> None:
    client, fake = make_client()

    r = client.get("/api/v1/health")
    check("health 200", r.status_code == 200, r.text)
    check("health envelope", r.json()["ok"] is True)
    check("health auth state", r.json()["data"]["auth"]["authenticated"] is True)

    r = client.get("/api/v1/devices")
    check("list devices 200", r.status_code == 200, r.text)
    device = r.json()["data"][0]
    check("device enrichment", device["home"] == "我的家" and device["room"] == "客厅")

    r = client.get("/api/v1/homes")
    check("list homes 200", r.status_code == 200 and r.json()["data"][0]["name"] == "我的家")

    r = client.get("/api/v1/devices/did-1/properties")
    check("read all properties", r.status_code == 200, r.text)
    values = r.json()["data"]
    check("bool property", values["on"] is True)
    check("int property", values["brightness"] == 60)

    r = client.put("/api/v1/devices/did-1/properties/on", json={"value": "false"})
    check("set bool property 200", r.status_code == 200, r.text)
    last = fake.calls[-1][1]
    check("bool coercion 'false' -> False", last["value"] is False, str(last))

    r = client.post("/api/v1/devices/did-1/actions/toggle", json={})
    check("run action 200", r.status_code == 200, r.text)
    check("action payload", fake.calls[-1][1]["did"] == "did-1")

    r = client.post(
        "/api/v1/raw/props/get",
        json={"params": {"did": "did-1", "siid": 2, "piid": 2}},
    )
    check("raw props/get 200", r.status_code == 200 and r.json()["data"]["value"] == 60, r.text)

    r = client.get("/api/v1/devices/not-exist")
    check("unknown device -> 404 envelope", r.status_code == 404, r.text)
    check("error shape", r.json()["error"]["code"] == "NOT_FOUND")

    # Unauthenticated path
    anon, _ = make_client(authenticated=False)
    r = anon.get("/api/v1/devices")
    check("not authenticated -> 401", r.status_code == 401, r.text)
    check("not authenticated code", r.json()["error"]["code"] == "NOT_AUTHENTICATED")

    # API key guard
    guarded, _ = make_client(api_key="secret", authenticated=False)
    r = guarded.get("/api/v1/devices")
    check("missing api key -> 401", r.status_code == 401 and r.json()["error"]["code"] == "INVALID_API_KEY", r.text)
    r = guarded.get("/api/v1/devices", headers={"X-API-Key": "secret"})
    check("correct api key passes guard", r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED", r.text)
    r = guarded.get("/api/v1/health")
    check("health is public with api key", r.status_code == 200, r.text)

    # Shutdown endpoint must always require an API Key.
    no_key, _ = make_client()
    r = no_key.post("/api/v1/system/shutdown")
    check(
        "shutdown requires configured api key",
        r.status_code == 401 and r.json()["error"]["code"] == "SHUTDOWN_API_KEY_REQUIRED",
        r.text,
    )

    called: list[bool] = []
    shutdown_client, _ = make_client(
        api_key="secret", authenticated=False, shutdown_hook=lambda: called.append(True)
    )
    r = shutdown_client.post("/api/v1/system/shutdown")
    check(
        "shutdown rejects missing api key",
        r.status_code == 401 and r.json()["error"]["code"] == "INVALID_API_KEY",
        r.text,
    )
    r = shutdown_client.post("/api/v1/system/shutdown", headers={"X-API-Key": "secret"})
    check("shutdown accepts X-API-Key", r.status_code == 200 and bool(called), r.text)
    r = shutdown_client.post("/api/v1/system/shutdown?api_key=secret")
    check("shutdown accepts query api_key", r.status_code == 200 and len(called) == 2, r.text)

    # --- securestore: encrypted at rest, plaintext in memory -------------
    # Force the file-backed AES-GCM backend for deterministic offline tests.
    prev_backend = os.environ.get("MIJIA_APP_SECURE_BACKEND")
    os.environ["MIJIA_APP_SECURE_BACKEND"] = "file"
    try:
        secret = "my-super-secret-key-123"
        data_dir = _TMP / "secure"
        token = securestore.seal(secret, data_dir)
        check("seal produces prefixed token", token.startswith(securestore.FILE_AES), token)
        check("seal hides plaintext in token", secret not in token, token)
        raw_config = (data_dir / ".masterkey").read_text(encoding="ascii").strip()
        check("master key file is 32 bytes hex", len(raw_config) == 64, raw_config)
        check("unseal round-trip", securestore.unseal(token, data_dir) == secret)
        check("seal is idempotent", securestore.seal(token, data_dir) == token)
        android_token = securestore.ANDROID + "abcd1234"
        check(
            "android token passes through untouched",
            securestore.unseal(android_token, data_dir) == android_token,
        )
        check("legacy plaintext passes through", securestore.unseal(secret, data_dir) == secret)

        # config save/load keeps the key encrypted on disk but plaintext in memory.
        cfg = load_config(env={"MIJIA_APP_DATA_DIR": str(data_dir / "cfg")})
        cfg.api_key = secret
        saved = cfg.save()
        saved_text = saved.read_text(encoding="utf-8")
        check("config.json has no clear-text key", secret not in saved_text, saved_text)
        reloaded = load_config(config_file=saved, env={"MIJIA_APP_DATA_DIR": str(data_dir / "cfg")})
        check("config load decrypts key to memory", reloaded.api_key == secret, str(reloaded.api_key))
        check("public_dict never leaks key", reloaded.public_dict()["api_key"] is True)
    finally:
        if prev_backend is None:
            os.environ.pop("MIJIA_APP_SECURE_BACKEND", None)
        else:
            os.environ["MIJIA_APP_SECURE_BACKEND"] = prev_backend

    print("\nALL SMOKE TESTS PASSED")


if __name__ == "__main__":
    main()

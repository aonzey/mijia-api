"""Non-blocking QR login coordinator for the HTTP service."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Optional

from vendor.mijiaAPI import mijiaAPI
from vendor.mijiaAPI.errors import LoginError

from .bridge import MijiaBridge


class LoginManager:
    """Starts QR login in a background thread and exposes pollable status."""

    def __init__(self, bridge: MijiaBridge):
        self.bridge = bridge
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._api: Optional[mijiaAPI] = None
        self._qr_url: Optional[str] = None
        self._login_url: Optional[str] = None
        self._started_at = 0.0
        self._status: dict[str, Any] = {"status": "idle", "message": "无正在进行的登录"}

    def _fresh_api(self) -> mijiaAPI:
        path = Path(self.bridge.cfg.auth_path)
        try:
            return mijiaAPI(auth_data_path=str(path))
        except json.JSONDecodeError:
            backup = path.with_name(
                f"auth.json.corrupt-{int(time.time())}"
            )
            path.replace(backup)
            return mijiaAPI(auth_data_path=str(path))

    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {**self._status, "qr_url": self._qr_url}

            api = self._fresh_api()
            try:
                login_data = api._get_qr_login_data()
            except LoginError as exc:
                return {"status": "error", "message": f"获取二维码失败: {exc}"}
            except Exception as exc:
                return {"status": "error", "message": f"获取二维码失败: {exc}"}

            if login_data.get("refreshed"):
                self.bridge.adopt_api(api)
                return {
                    "status": "success",
                    "message": "Token 刷新成功，无需扫码",
                    "qr_url": None,
                }

            self._api = api
            self._qr_url = login_data.get("qr")
            self._login_url = login_data.get("loginUrl")
            self._started_at = time.time()
            self._status = {"status": "pending", "message": "等待米家 APP 扫码（2 分钟内有效）"}
            self._thread = threading.Thread(
                target=self._worker, args=(api, login_data), daemon=True,
                name="mijia-qr-login",
            )
            self._thread.start()
            return {
                **self._status,
                "qr_url": self._qr_url,
                "login_url": self._login_url,
                "expires_in": 120,
            }

    def _worker(self, api: mijiaAPI, login_data: dict) -> None:
        try:
            api._complete_qr_login(login_data)
        except LoginError as exc:
            with self._lock:
                self._status = {"status": "error", "message": f"登录失败: {exc}"}
            return
        except Exception as exc:
            with self._lock:
                self._status = {"status": "error", "message": f"登录失败: {exc}"}
            return
        with self._lock:
            self._status = {"status": "success", "message": "登录成功"}
            self.bridge.adopt_api(api)

    def status(self) -> dict[str, Any]:
        with self._lock:
            data = dict(self._status)
            data["qr_url"] = self._qr_url
            data["login_url"] = self._login_url
            if self._started_at:
                data["elapsed"] = round(time.time() - self._started_at, 1)
            if data["status"] in ("success", "error"):
                # reset while keeping the last result visible to the caller
                self._thread = None
                self._api = None
            return data
